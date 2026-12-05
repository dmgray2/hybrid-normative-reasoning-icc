# analysis_2_mixed_models.R  (2026-11-29; v2 folder, evening: includes Gemini 4 Argon)
# ROBUSTNESS CHECK: mixed-effects logistic regression. This is a second opinion on the main analysis in
# analysis_1_main.R, not a replacement for it.
# Needs the package lme4 (you have it). Uses every model that was run in BOTH conditions (hybrid and
# direct): the four GPT models and Gemini 4 Argon. The other Gemini models have hybrid runs only and are
# left out: adding hybrid-only data would mix up model differences with the hybrid-vs-direct difference.
#
# HOW TO RUN IN RSTUDIO
#   1. File > Open File... and open this script.
#   2. Session > Set Working Directory > To Source File Location
#   3. Click Source, or run line by line with Ctrl+Enter.
#
# THE IDEA IN PLAIN LANGUAGE
#   Each row of the data is one answer's result on one fact: correct = 1 or 0.
#   A logistic regression models the PROBABILITY of a correct answer on the log-odds scale.
#   (odds = p / (1 - p); log-odds = log(odds). A coefficient b means "multiplies the odds by exp(b)".)
#   "Mixed" means we also let some things vary at random instead of treating all rows as independent:
#     (1 | fact_id)   some facts are simply harder than others; every fact gets its own baseline difficulty
#     (1 | answer_id) some answers are simply better than others (an answer's 17 facts are not independent)
#   The number we care about is the 'condition' coefficient: how much better hybrid is than direct,
#   after allowing for hard facts and for answer-to-answer variation.

library(lme4)

dat <- read.csv("fact_level_v2.csv", stringsAsFactors = FALSE)
# models run in both conditions (found from the data, not typed in)
both <- intersect(unique(dat$model[dat$condition == "hybrid"]), unique(dat$model[dat$condition == "direct"]))
cat("Models run in both conditions:", paste(both, collapse = " | "), "\n")
paired <- dat[dat$model %in% both, ]
paired$condition <- factor(paired$condition, levels = c("direct", "hybrid"))  # 'direct' is the baseline
paired$model <- factor(paired$model, levels = unique(paired$model))
paired$fact_id <- factor(paired$fact_id)
paired$answer_id <- factor(paired$answer_id)
paired12 <- paired[paired$judgment_row == 0, ]   # same data without the five judgment rows
gpt   <- droplevels(paired[paired$family == "GPT", ])     # for the GPT-only check
gpt12 <- droplevels(paired12[paired12$family == "GPT", ])

# ---- helper: fit a model, keep the warnings, never stop the script on an error ------------------------
fit_glmer <- function(formula, data) {
  warns <- character(0)
  fit <- withCallingHandlers(
    tryCatch(glmer(formula, data = data, family = binomial,
                   control = glmerControl(optimizer = "bobyqa", optCtrl = list(maxfun = 2e5))),
             error = function(e) { cat("  MODEL FAILED:", conditionMessage(e), "\n"); NULL }),
    warning = function(w) { warns <<- c(warns, conditionMessage(w)); invokeRestart("muffleWarning") })
  list(fit = fit, warnings = unique(warns))
}

# ---- helper: print the fixed effects as odds ratios with 95% Wald confidence intervals -----------------
report <- function(res, label) {
  cat("\n---", label, "---\n")
  if (is.null(res$fit)) return(invisible(NULL))
  fe <- coef(summary(res$fit))
  out <- data.frame(term = rownames(fe), odds_ratio = exp(fe[, "Estimate"]),
                    ci_low = exp(fe[, "Estimate"] - 1.96 * fe[, "Std. Error"]),
                    ci_high = exp(fe[, "Estimate"] + 1.96 * fe[, "Std. Error"]),
                    p_value = fe[, "Pr(>|z|)"])
  print(transform(out, odds_ratio = signif(odds_ratio, 3), ci_low = signif(ci_low, 3),
                  ci_high = signif(ci_high, 3), p_value = signif(p_value, 3)), row.names = FALSE)
  vc <- as.data.frame(VarCorr(res$fit))
  sds <- vc[is.na(vc$var2), ]      # rows with no second variable are standard deviations
  cat("random-effect standard deviations:",
      paste0(sds$grp, " (", ifelse(is.na(sds$var1), "", sds$var1), ") = ", round(sds$sdcor, 2), collapse = "; "), "\n")
  cors <- vc[!is.na(vc$var2), ]    # rows with two variables are correlations (only in Model 3)
  if (nrow(cors)) cat("correlation between a fact's baseline difficulty and its hybrid advantage:",
                      round(cors$sdcor, 2), "\n")
  cat("singular fit (a random effect estimated as ~0):", isSingular(res$fit), "\n")
  if (length(res$warnings)) cat("WARNINGS:", paste(res$warnings, collapse = " | "), "\n")
  invisible(out)
}

# ---- MODEL 1: one hybrid-vs-direct effect for all models run in both conditions -----------------------
# Read the 'conditionhybrid' row: odds ratio = how many times higher the odds of a correct finding are
# in the hybrid than in the direct condition.
m1  <- fit_glmer(correct ~ condition + (1 | fact_id) + (1 | answer_id), paired)
r1  <- report(m1, "MODEL 1 (all 17 facts): condition effect")
m1b <- fit_glmer(correct ~ condition + (1 | fact_id) + (1 | answer_id), paired12)
r1b <- report(m1b, "MODEL 1 (12 facts, judgment rows set aside): condition effect")
# check: the same model on the four GPT models only (the v1 analysis)
g1  <- fit_glmer(correct ~ condition + (1 | fact_id) + (1 | answer_id), gpt)
rg1 <- report(g1, "CHECK, GPT models only (all 17 facts): condition effect")
g1b <- fit_glmer(correct ~ condition + (1 | fact_id) + (1 | answer_id), gpt12)
rg1b <- report(g1b, "CHECK, GPT models only (12 facts): condition effect")

# ---- MODEL 2: does the hybrid advantage differ between the models? -------------------------------------
# Compares a model with a separate hybrid-vs-direct effect for each model (interaction) against one
# without. A small p-value in the likelihood-ratio test means the size of the gap depends on the model.
m_add <- fit_glmer(correct ~ condition + model + (1 | fact_id) + (1 | answer_id), paired)
m_int <- fit_glmer(correct ~ condition * model + (1 | fact_id) + (1 | answer_id), paired)
cat("\n--- MODEL 2: does the hybrid advantage differ by model? (likelihood-ratio test) ---\n")
if (!is.null(m_add$fit) && !is.null(m_int$fit)) {
  print(anova(m_add$fit, m_int$fit))
  cat("singular fit, model without interaction:", isSingular(m_add$fit),
      "| with interaction:", isSingular(m_int$fit), "\n")
  cat("(TRUE means a random effect was estimated as ~0; the test is then less trustworthy.)\n")
  if (length(m_int$warnings)) cat("WARNINGS (interaction model):", paste(m_int$warnings, collapse = " | "), "\n")
} else cat("one of the models failed; no test\n")

# ---- MODEL 3: does the hybrid advantage differ between FACTS? -----------------------------------------
# Adds a random 'slope': each fact gets its own size of hybrid advantage. With only 17 facts this model
# is demanding and may fail or report a singular fit; if so, treat it as inconclusive, not as a result.
m3 <- fit_glmer(correct ~ condition + (1 + condition | fact_id) + (1 | answer_id), paired)
report(m3, "MODEL 3: condition effect with a fact-specific hybrid advantage")

# ---- save the headline rows ---------------------------------------------------------------------------
keep <- rbind(cbind(models = "GPT + Gemini 4 Argon", subset = "all17",  r1[r1$term == "conditionhybrid", ]),
              cbind(models = "GPT + Gemini 4 Argon", subset = "excl12", r1b[r1b$term == "conditionhybrid", ]),
              cbind(models = "GPT only (check)",     subset = "all17",  rg1[rg1$term == "conditionhybrid", ]),
              cbind(models = "GPT only (check)",     subset = "excl12", rg1b[rg1b$term == "conditionhybrid", ]))
write.csv(keep, "results_E_mixed_model_condition_effect.csv", row.names = FALSE)

cat("\nHOW TO READ THIS\n")
cat("- Compare with analysis_1_main.R: the direction and rough size should agree. If they disagree, trust neither\n")
cat("  until we know why.\n")
cat("- Hybrid accuracy is near 1.00, so some facts have almost no variation in the hybrid condition. That makes\n")
cat("  odds ratios very large with very wide intervals. Look at the direction and the interval, not the exact number.\n")
cat("- Still one case: the model estimates how much HARDER direct is on THESE facts, not on facts in general.\n")
