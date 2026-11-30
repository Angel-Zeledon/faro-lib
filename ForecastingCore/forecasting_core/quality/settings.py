"""Thresholds of the quality analysis, in one place."""

MIN_RUNS = 30            # below this no model is fitted: the answer would be noise
GBM_MIN_RUNS = 200       # gradient boosting from here; a linear model below
MIN_PARAM_COVERAGE = 0.5 # a parameter missing in more than half the runs is dropped
CV_FOLDS = 5
RELIABLE_R2 = 0.15       # out-of-fold R2 under which the model is declared unreliable
TARGET_QUANTILE = 0.25   # "best runs" = the lowest-scrap quarter
MIN_LOT_RUNS = 5         # a lot is tested only with this many runs
ALPHA = 0.05
SPC_MIN_RUNS = 25        # a line needs this many runs for control limits
SPC_MIN_BASELINE = 20
SPC_MAX_BASELINE = 100
MAX_DEVIATIONS = 300
RECENT_RUNS = 50
