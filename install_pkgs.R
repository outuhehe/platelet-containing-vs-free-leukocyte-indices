# install_pkgs.R -- install and verify the R packages used by the DuckDB pipeline.
# Run once on a fresh machine: Rscript install_pkgs.R
this_file <- normalizePath(sub("^--file=", "",
  grep("^--file=", commandArgs(FALSE), value = TRUE)[1]), winslash = "/")
ra_root <- normalizePath(dirname(this_file), winslash = "/")

rlib <- file.path(ra_root, "Rlib")
if (dir.exists(rlib)) .libPaths(c(rlib, .libPaths()))

if (is.null(getOption("repos")) || identical(getOption("repos"), c(CRAN = "@CRAN@"))) {
  options(repos = c(CRAN = "https://cloud.r-project.org"))
}

cran_pinned <- c(
  data.table = "1.18.6.1",
  pROC       = "1.19.1",
  survival   = "3.8.6",
  survRM2    = "1.0.5"
)
pinned_pv <- lapply(cran_pinned, package_version)

installed_pv <- function(p) {
  if (requireNamespace(p, quietly = TRUE)) packageVersion(p) else NULL
}
ver_satisfies <- function(have, want) !is.null(have) && isTRUE(have == want)

need <- character(0)
for (p in names(cran_pinned)) {
  if (!ver_satisfies(installed_pv(p), pinned_pv[[p]])) need <- c(need, p)
}
if (length(need) == 0) {
  cat("All required R packages are present at the pinned versions; no network access needed.\n")
  status <- vapply(names(cran_pinned), function(p) {
    sprintf("  %-12s %-9s %s", p, as.character(packageVersion(p)),
            dirname(dirname(system.file(package = p))))
  }, character(1))
  cat("Package status:\n"); cat(paste(status, collapse = "\n"), "\n")
  quit(save = "no", status = 0L)
}

if (!requireNamespace("remotes", quietly = TRUE)) {
  cat("Installing remotes (required for version pinning)...\n")
  install.packages("remotes", quiet = TRUE)
}

for (p in names(cran_pinned)) {
  want <- pinned_pv[[p]]
  have <- installed_pv(p)
  if (ver_satisfies(have, want)) {
    cat(sprintf("  %-11s %s already at pinned version\n", p, cran_pinned[[p]]))
  } else {
    cat(sprintf("  %-11s installing pinned %s (current: %s)\n", p, cran_pinned[[p]],
                if (is.null(have)) "absent" else as.character(have)))
    remotes::install_version(p, version = cran_pinned[[p]], upgrade = "never", quiet = TRUE)
  }
}

status <- vapply(names(cran_pinned), function(p) {
  ok <- requireNamespace(p, quietly = TRUE)
  sprintf("  %-12s %-9s %s", p, as.character(if (ok) packageVersion(p) else "MISSING"),
          if (ok) dirname(dirname(system.file(package = p))) else "")
}, character(1))
cat("Package status:\n"); cat(paste(status, collapse = "\n"), "\n")

mismatch <- character(0)
for (p in names(cran_pinned)) {
  if (!ver_satisfies(installed_pv(p), pinned_pv[[p]]))
    mismatch <- c(mismatch, paste0(p, "!=", cran_pinned[[p]]))
}
if (length(mismatch) > 0) stop("Version pinning not satisfied: ", paste(mismatch, collapse = ", "))
cat("All required R packages are present at the pinned versions.\n")
