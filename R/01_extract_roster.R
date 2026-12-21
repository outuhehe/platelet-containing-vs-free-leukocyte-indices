# =============================================================================
# 01_extract_roster.R
# Validate the DuckDB extraction outputs written by run_platelet_all.py:
#   outputs/interim/cbc_available_case_panels.csv
#   outputs/interim/cohort_roster_2376.csv
#   outputs/interim/D2_ICD9_45_46_codebook.csv
#   outputs/interim/ICD10_actual_target_codes.csv
#   outputs/interim/cbc_available_case_index.csv
# Frozen assertions: 2376 rows / 181 deaths / 879 complete five-index cases /
# 87 complete-case deaths. Row-level files stay local under the PhysioNet DUA.
# =============================================================================
this_file <- normalizePath(sub("^--file=", "",
  grep("^--file=", commandArgs(FALSE), value = TRUE)[1]), winslash = "/")
ra_root <- normalizePath(file.path(dirname(this_file), ".."), winslash = "/")
Sys.setenv(RA_ROOT = ra_root)
source(file.path(ra_root, "R", "00_common.R"))

panels <- read_interim("cbc_available_case_panels.csv")
roster <- read_interim("cohort_roster_2376.csv")
icd9_cb <- read_interim("D2_ICD9_45_46_codebook.csv")
icd10_cb <- read_interim("ICD10_actual_target_codes.csv")
case_index <- read_interim("cbc_available_case_index.csv")

n_row <- nrow(roster); n_death <- sum(roster$hospital_expire_flag == 1L)
n_complete <- sum(as.logical(roster$complete_five_index))
n_complete_death <- sum(roster$hospital_expire_flag[as.logical(roster$complete_five_index)])
stopifnot(n_row == 2376L, n_death == 181L,
          n_complete == 879L, n_complete_death == 87L)
stopifnot(nrow(panels) > 0L, length(unique(panels$hadm_id)) > 0L)
stopifnot(nrow(icd9_cb) == 88L, nrow(icd10_cb) == 195L)
stopifnot(nrow(case_index) == 886L,
          sum(case_index$source == "frozen_export") == 879L,
          sum(case_index$source == "panel_derived") == 7L,
          sum(is.na(case_index$siri)) == 7L,
          sum(is.na(case_index$piv)) == 7L)
log_msg("Query A panels:", nrow(panels), "rows | unique hadm:", length(unique(panels$hadm_id)))
log_msg("Query B roster:", n_row, "rows | deaths:", n_death,
        "| complete five-index:", n_complete, "| complete deaths:", n_complete_death)
log_msg("Auxiliary codebooks and 886-row index verified.")
