# analysis_3_table_figure.R  (2026-11-29)
# Makes (1) table_main.tex, a LaTeX table fragment, and
#       (2) figure_fact_grid.pdf, a per-fact grid for the paper.
# Base R only. Run analysis_1_main.R first (it writes results_A_accuracy.csv).
# Set the working directory to this folder, then Source.

acc  <- read.csv("results_A_accuracy.csv", stringsAsFactors = FALSE)
hyb  <- read.csv("per_answer_hybrid_v2.csv", stringsAsFactors = FALSE)
dir  <- read.csv("per_answer_direct_v2.csv", stringsAsFactors = FALSE)
fl   <- read.csv("fact_level_v2.csv", stringsAsFactors = FALSE)

# ---------- TABLE ----------
models <- unique(hyb$model)                     # order as in the data
setting <- tapply(hyb$reasoning_setting, hyb$model, function(x) x[1])
miss_h <- tapply(hyb$missing_matches, hyb$model, mean)
miss_d <- tapply(dir$missing_matches, dir$model, mean)

get_acc <- function(subset, cond, m) {
  r <- acc[acc$subset == subset & acc$condition == cond & acc$model == m, ]
  if (nrow(r) == 0) return(NULL)
  r[1, ]
}
fmt  <- function(x) sprintf("%.2f", floor(x * 100 + 0.5 + 1e-9) / 100)  # round half up
cell_ci <- function(subset, cond, m) {
  r <- get_acc(subset, cond, m)
  if (is.null(r)) return("--")
  sprintf("%s [%s, %s]", fmt(r$accuracy), fmt(r$ci_low), fmt(r$ci_high))
}
cell_mean <- function(subset, cond, m) {
  r <- get_acc(subset, cond, m)
  if (is.null(r)) return("--")
  fmt(r$accuracy)
}
esc <- function(s) gsub("_", "\\\\_", s)

lines <- c(
  "\\begin{table}[t]",
  "\\centering\\small",
  "\\setlength{\\tabcolsep}{4pt}",
  "\\begin{tabular}{llcccccc}",
  "\\toprule",
  " & & \\multicolumn{2}{c}{Finding accuracy, 17 facts} & \\multicolumn{2}{c}{12 facts$^{a}$} & \\multicolumn{2}{c}{Facts missed (of 48)} \\\\",
  "\\cmidrule(lr){3-4}\\cmidrule(lr){5-6}\\cmidrule(lr){7-8}",
  "Model & Reasoning & Hybrid [95\\% CI] & Direct [95\\% CI] & Hybrid & Direct & Hybrid & Direct \\\\",
  "\\midrule")
for (m in models) {
  dm <- if (m %in% names(miss_d)) sprintf("%.1f", miss_d[m]) else "--"
  lines <- c(lines, sprintf("%s & %s & %s & %s & %s & %s & %.1f & %s \\\\",
    esc(m), esc(setting[m]),
    cell_ci("all17", "hybrid", m), cell_ci("all17", "direct", m),
    cell_mean("excl12", "hybrid", m), cell_mean("excl12", "direct", m),
    miss_h[m], dm))
}
lines <- c(lines, "\\bottomrule",
  "\\end{tabular}",
  "\\caption{Finding accuracy by model and condition (means over 3 replicates $\\times$ 3 fact orders; intervals are bootstrap intervals over facts). A missed in-scope fact counts as incorrect. -- = condition not run. $^{a}$ Five judgment rows set aside.}",
  "\\label{tab:main}",
  "\\end{table}")
writeLines(lines, "table_main.tex")
cat("Wrote table_main.tex\n")

# ---------- FIGURE: per-fact grid ----------
# models run in both conditions, found from the data (4 GPT models + Gemini 4 Argon), in data order
gpt <- intersect(unique(fl$model[fl$condition == "direct"]), unique(fl$model[fl$condition == "hybrid"]))
short <- c("GPT-5.4 (none)" = "5.4 none", "GPT-5.4 (medium)" = "5.4 med", "GPT-6.2 Sol" = "Sol",
           "GPT-6.2 Astra" = "Astra", "Gemini 4 Argon" = "Argon")
if (!all(gpt %in% names(short))) stop("no short label for: ", paste(setdiff(gpt, names(short)), collapse = ", "))
fl <- fl[fl$model %in% gpt, ]

prop <- function(cond) {
  x <- fl[fl$condition == cond, ]
  tapply(x$correct, list(x$fact_id, x$model), mean)[, gpt, drop = FALSE]
}
pd <- prop("direct"); ph <- prop("hybrid")
meta <- unique(fl[, c("fact_id", "factor_subtype", "judgment_row")])
meta <- meta[match(rownames(pd), meta$fact_id), ]
ord <- order(rowMeans(pd), decreasing = FALSE)   # hardest for direct at the top
pd <- pd[ord, , drop = FALSE]; ph <- ph[ord, , drop = FALSE]; meta <- meta[ord, ]
labs <- paste0(sub("AHMAD_BASE_", "", meta$fact_id), " ", gsub("_", " ", meta$factor_subtype),
               ifelse(meta$judgment_row == 1, " *", ""))

M <- cbind(pd, ph); nr <- nrow(M); nc <- ncol(M)
pdf("figure_fact_grid.pdf", width = 8.4, height = 5.6)
par(mar = c(1, 15, 5.5, 0.5))
# one colour per count of correct answers (0 to 9): red = 0-3, yellow = 4-6, green = 7-9
# red gets lighter from 0 to 3; yellow and green get darker as the count rises
count_cols <- c("#B2182B", "#D6604D", "#EF8A7C", "#F7B6A8",   # 0, 1, 2, 3  (dark red to light red)
                "#FFF3A8", "#FFE066", "#F2C200",               # 4, 5, 6     (light to darker yellow)
                "#B7E1A1", "#66BD63", "#1A7F37")               # 7, 8, 9     (light to dark green)
dark_cell <- c(0, 1, 8, 9)                                     # counts that get white text
plot(NA, xlim = c(0.5, nc + 1.0), ylim = c(nr + 0.5, 0.5), axes = FALSE, xlab = "", ylab = "")
for (i in 1:nr) for (j in 1:nc) {
  v <- M[i, j]; xx <- j + ifelse(j > length(gpt), 0.5, 0)
  k <- round(v * 9)
  rect(xx - 0.5, i - 0.5, xx + 0.5, i + 0.5, col = count_cols[k + 1], border = "white")
  text(xx, i, sprintf("%d/9", k), cex = 0.7, col = ifelse(k %in% dark_cell, "white", "black"))
}
xs <- c(1:length(gpt), (length(gpt) + 1):nc + 0.5)
mtext(rep(short[gpt], 2), side = 3, at = xs, line = 0.2, cex = 0.75, las = 2, adj = 0)
mtext("Direct", side = 3, at = mean(xs[1:length(gpt)]), line = 3.6, font = 2, cex = 0.9)
mtext("Hybrid", side = 3, at = mean(xs[(length(gpt) + 1):nc]), line = 3.6, font = 2, cex = 0.9)
axis(2, at = 1:nr, labels = labs, las = 1, tick = FALSE, cex.axis = 0.75)
mtext("Cell = answers (of 9) giving the reference finding. Red 0-3, yellow 4-6, green 7-9.  * = judgment row",
      side = 1, line = 0, cex = 0.65)
dev.off()
cat("Wrote figure_fact_grid.pdf\n")
