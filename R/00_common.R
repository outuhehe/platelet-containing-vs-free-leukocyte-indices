# =============================================================================
# 00_common.R -- Single source of truth for packages, config, paths and IO.
# Analysis scripts read local CSV files written by run_platelet_all.py.
# No database connection is used by any R stage.
# =============================================================================

# ---- locate the package root -------------------------------------------------
.this_file <- function() {
  args <- sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE))
  if (length(args)) normalizePath(args[1], winslash = "/", mustWork = FALSE) else NA_character_
}
RA_ROOT <- Sys.getenv("RA_ROOT", unset = NA_character_)
if (is.na(RA_ROOT) || RA_ROOT == "") {
  f <- .this_file()
  RA_ROOT <- if (!is.na(f)) normalizePath(file.path(dirname(f), ".."), winslash = "/") else getwd()
}
RA_ROOT <- normalizePath(RA_ROOT, winslash = "/")

# Project-local library first (self-contained deps such as survRM2), then global.
P_RLIB <- file.path(RA_ROOT, "Rlib")
if (dir.exists(P_RLIB)) .libPaths(c(P_RLIB, .libPaths()))

suppressPackageStartupMessages({
  library(data.table)
})

# Load analysis-only packages on demand (not every script needs pROC/survRM2).
load_analysis_pkgs <- function(...) {
  need <- c(...)
  suppressPackageStartupMessages(for (p in need) library(p, character.only = TRUE))
}

# Standard paths (replaces scattered "outputs/..." relative strings)
P_CFG     <- file.path(RA_ROOT, "config")
P_SQL     <- file.path(RA_ROOT, "sql")
P_R       <- file.path(RA_ROOT, "R")
P_TESTS   <- file.path(RA_ROOT, "tests")
P_OUT     <- file.path(RA_ROOT, "outputs")
P_INTERIM <- file.path(P_OUT, "interim")
P_TABLES  <- file.path(P_OUT, "tables")
P_FIGURES <- file.path(P_OUT, "figures")
P_LOGS    <- file.path(P_OUT, "logs")
for (p in c(P_INTERIM, P_TABLES, P_FIGURES, P_LOGS)) dir.create(p, showWarnings = FALSE, recursive = TRUE)

# ---- IO helpers (data.table), routed to standard folders ---------------------
read_interim <- function(name, ...) {
  fread(file.path(P_INTERIM, if (grepl("\\.", name)) name else paste0(name, ".csv")), ...)
}
write_interim <- function(x, name, ...) {
  fwrite(x, file.path(P_INTERIM, paste0(name, ".csv")), ...)
}
read_table <- function(name, ...) {
  fread(file.path(P_TABLES, if (grepl("\\.", name)) name else paste0(name, ".csv")), ...)
}
write_table <- function(x, name, ...) {
  fwrite(x, file.path(P_TABLES, paste0(name, ".csv")), ...)
}
log_msg <- function(...) {
  msg <- paste0(format(Sys.time(), "%H:%M:%S"), " | ", paste0(...))
  cat(msg, "\n")
  msg
}
