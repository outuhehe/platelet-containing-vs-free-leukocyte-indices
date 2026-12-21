# =============================================================================
# 02_extract_index_panel.R
# Validate the 879-row strict five-index panel written by run_platelet_all.py
# from sql/cbc_export_v2.sql. Frozen assertion: 879 rows / 87 deaths.
# =============================================================================
this_file <- normalizePath(sub("^--file=", "",
  grep("^--file=", commandArgs(FALSE), value = TRUE)[1]), winslash = "/")
ra_root <- normalizePath(file.path(dirname(this_file), ".."), winslash = "/")
Sys.setenv(RA_ROOT = ra_root)
source(file.path(ra_root, "R", "00_common.R"))

dt <- read_interim("cbc_export_v2.csv")
required_cols <- c("nlr", "sii", "piv", "siri", "plr", "anc_single",
                   "plt", "hospital_expire_flag")
if (nrow(dt) != 879L)
  stop("Index panel does not match frozen row count 879; inspect sql/cbc_export_v2.sql")
if (sum(as.integer(dt$hospital_expire_flag)) != 87L)
  stop("Index panel does not match frozen death count 87")
absent <- setdiff(required_cols, names(dt))
if (length(absent) > 0L)
  stop("Index panel missing required columns: ", paste(absent, collapse = ", "))
log_msg("Index panel verified:", nrow(dt), "rows |", sum(as.integer(dt$hospital_expire_flag)), "deaths")
