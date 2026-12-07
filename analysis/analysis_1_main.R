# MAIN ANALYSIS: accuracy with confidence intervals, hybrid vs direct, consistency.
# Uses base R (no packages)
#
##   The sample is the 17 mitigation facts, not the answers. All answers are about the same case, read in
#   three orders and repeated three times, so they are NOT independent cases. We therefore:
#     (a) work out, for each fact, the share of that model's 9 answers that got it right (a number 0..1),
#     (b) treat those 17 numbers as the data, and
#     (c) get a confidence interval by "bootstrapping the facts": draw 17 facts at random WITH replacement
#         (so some facts appear twice and some not at all), recompute the average, repeat 10,000 times,
#         and take the middle 95% of those averages. This shows how much the result depends on WHICH
#         facts happen to be in the case.

dat <- read.csv("fact_level_v2.csv", stringsAsFactors = FALSE)
set.seed(20261129)   # fixes the random draws so you and Abhin get the same numbers
B <- 10000           # number of bootstrap repeats

# Models in the order they appear in the file
model_order <- unique(dat$model)

# ---- helper functions ---------------------------------------------------------------------------------
# share of answers that got each fact right, one number per fact
fact_props <- function(d) tapply(d$correct, d$fact_id, mean)

# bootstrap the facts: p is a vector with one value per fact; returns B resampled averages
boot_mean <- function(p, B) {
  n <- length(p)
  replicate(B, mean(p[sample.int(n, n, replace = TRUE)]))
}
ci95 <- function(x) unname(quantile(x, c(0.025, 0.975)))

subsets <- list(all17 = dat, excl12 = dat[dat$judgment_row == 0, ])

# ---- PART A. Accuracy per model and condition, with 95% CI --------------------------------------------
# 'all17' uses all 17 in-scope facts; 'excl12' sets aside the five facts whose reference answer rests on
# our own decisions (F01, F02, F07, F08, F25).
partA <- NULL
for (s in names(subsets)) {
  d <- subsets[[s]]
  for (cond in c("hybrid", "direct")) {
    for (m in model_order) {
      dd <- d[d$model == m & d$condition == cond, ]
      if (nrow(dd) == 0) next
      p <- fact_props(dd)
      b <- boot_mean(p, B)
      partA <- rbind(partA, data.frame(subset = s, condition = cond, model = m,
                                       n_facts = length(p), n_answers = length(unique(dd$answer_id)),
                                       accuracy = mean(p), ci_low = ci95(b)[1], ci_high = ci95(b)[2]))
    }
  }
}
cat("\n===== PART A. Finding accuracy with 95% bootstrap CI (resampling facts) =====\n")
print(transform(partA, accuracy = round(accuracy, 3), ci_low = round(ci_low, 3), ci_high = round(ci_high, 3)),
      row.names = FALSE)
write.csv(partA, "results_A_accuracy.csv", row.names = FALSE)

dd <- d[d$model == m & d$condition == cond, ]
# ---- PART B. Hybrid vs direct, same model (paired by fact) --------------------------------------------
# Uses every model run in both conditions (the four GPT models and Gemini 4 Argon). For each fact: difference = (share right in hybrid)
# minus (share right in direct). A positive difference means the hybrid did better on that fact.
# Sign test: among facts where the two conditions differ, how many favour the hybrid? If there were no
# real difference we would expect about half. binom.test() gives the exact probability.
both <- intersect(unique(dat$model[dat$condition == "hybrid"]), unique(dat$model[dat$condition == "direct"]))
partB <- NULL
for (s in names(subsets)) {
  d <- subsets[[s]]
  for (m in both) {
    ph <- fact_props(d[d$model == m & d$condition == "hybrid", ])
    pd <- fact_props(d[d$model == m & d$condition == "direct", ])
    diff <- ph - pd[names(ph)]
    b <- boot_mean(diff, B)
    npos <- sum(diff > 0); nneg <- sum(diff < 0); nties <- sum(diff == 0)
    p_sign <- if (npos + nneg > 0) binom.test(npos, npos + nneg, 0.5)$p.value else NA
    partB <- rbind(partB, data.frame(subset = s, model = m, n_facts = length(diff),
                                     mean_diff_hybrid_minus_direct = mean(diff),
                                     ci_low = ci95(b)[1], ci_high = ci95(b)[2],
                                     facts_favouring_hybrid = npos, facts_favouring_direct = nneg,
                                     facts_tied = nties, sign_test_p = p_sign))
  }
}
cat("\n===== PART B. Hybrid minus direct, paired by fact (same model) =====\n")
print(transform(partB, mean_diff_hybrid_minus_direct = round(mean_diff_hybrid_minus_direct, 3),
                ci_low = round(ci_low, 3), ci_high = round(ci_high, 3), sign_test_p = signif(sign_test_p, 3)),
      row.names = FALSE)
write.csv(partB, "results_B_hybrid_vs_direct.csv", row.names = FALSE)

# ---- PART C. Consistency across the three replicates --------------------------------------------------
# For each narrative order and each fact: did all 3 replicates give the SAME finding (right or wrong)?
# Reported as the share of (order, fact) cells where all three agree. 1.00 = perfectly repeatable.
dat$cell <- paste(dat$model_key, dat$condition, dat$order, dat$fact_id)
agree <- tapply(dat$pred_finding, dat$cell, function(x) length(unique(x)) == 1)
cells <- unique(dat[, c("cell", "model", "condition")])
cells$agree <- as.logical(agree[cells$cell])
partC <- aggregate(agree ~ model + condition, data = cells, FUN = mean)
names(partC)[3] <- "share_cells_all_3_replicates_agree"
cat("\n===== PART C. Do the 3 replicates agree? (all 17 facts) =====\n")
print(transform(partC, share_cells_all_3_replicates_agree = round(share_cells_all_3_replicates_agree, 3)),
      row.names = FALSE)
write.csv(partC, "results_C_replicate_consistency.csv", row.names = FALSE)

# ---- PART D. Accuracy by narrative order (descriptive only) -------------------------------------------
partD <- aggregate(correct ~ model + condition + order, data = dat, FUN = mean)
partD_wide <- reshape(partD, idvar = c("model", "condition"), timevar = "order", direction = "wide")
names(partD_wide) <- sub("correct.", "order_", names(partD_wide), fixed = TRUE)
cat("\n===== PART D. Finding accuracy by narrative order C / N / D (all 17 facts) =====\n")
print(transform(partD_wide, order_C = round(order_C, 3), order_N = round(order_N, 3), order_D = round(order_D, 3)),
      row.names = FALSE)
write.csv(partD_wide, "results_D_by_order.csv", row.names = FALSE)

cat("\nDone. Four result files were written next to this script (results_*.csv).\n")
cat("REMINDER: one case, three orders; the rules were developed on this case. The intervals show\n")
cat("uncertainty about WHICH facts are in the case, not how the systems would do on other cases.\n")
