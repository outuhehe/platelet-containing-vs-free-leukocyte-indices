# =============================================================================
# 13_eicu_extract_panels.R
# Validate the eICU SICU aligned-panel CSV written by run_platelet_all.py from
# sql/eicu_extract_panels.sql. Rows are same-offset complete five-item panels.
# =============================================================================
this_file <- normalizePath(sub("^--file=", "",
  grep("^--file=", commandArgs(FALSE), value = TRUE)[1]), winslash = "/")
ra_root <- normalizePath(file.path(dirname(this_file), ".."), winslash = "/")
Sys.setenv(RA_ROOT = ra_root)
source(file.path(ra_root, "R", "00_common.R"))

panels <- read_interim("eicu_sicu_aligned_panels.csv")
need <- c("patientunitstayid", "uniquepid", "labresultoffset", "polys_pct",
          "lymphs_pct", "monos_pct", "wbc_k", "platelet_k")
absent <- setdiff(need, names(panels))
if (length(absent) > 0L) stop("eICU panels missing columns: ", paste(absent, collapse = ", "))
log_msg("Aligned panel rows =", nrow(panels),
        "; unique stays =", uniqueN(panels$patientunitstayid),
        "; unique patients =", uniqueN(panels$uniquepid),
        "; missing numeric components =",
        sum(!complete.cases(panels[, .(polys_pct, lymphs_pct, monos_pct, wbc_k, platelet_k)])))
