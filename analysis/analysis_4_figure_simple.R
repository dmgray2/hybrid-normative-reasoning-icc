# analysis_4_figure_simple.R  (2026-11-29)
# A small colour figure for the paper: finding accuracy by model, hybrid vs direct,
# with 95% intervals. Reads results_A_accuracy.csv (made by analysis_1_main.R).
# Writes figure_accuracy.pdf (5.4 x 3.4 inches) and figure_accuracy_snippet.tex.
# Set the working directory to this folder, then Source.

acc <- read.csv("results_A_accuracy.csv", stringsAsFactors = FALSE)
a <- acc[acc$subset == "all17", ]

models <- c("GPT-5.4 (none)", "GPT-5.4 (medium)", "GPT-6.2 Sol", "GPT-6.2 Astra",
            "Gemini 3.6 Flash", "Gemini 3.8 Flash", "Gemini 4 Neon",
            "Gemini 4 Argon", "Gemini 4 Hydrogen")
n <- length(models); ypos <- n:1
cols <- c(hybrid = "#0072B2", direct = "#D55E00")   # blue / orange, colour-blind safe

pdf("figure_accuracy.pdf", width = 5.4, height = 2.6, pointsize = 9)
par(mar = c(3.0, 9.2, 0.3, 0.8))
plot(NA, xlim = c(0, 1), ylim = c(0.5, n + 0.5), axes = FALSE, xlab = "", ylab = "")
abline(v = seq(0, 1, 0.2), col = "grey88")
abline(h = n - 4 + 0.5, col = "grey60", lty = 3)      # line between GPT and Gemini rows

draw <- function(cond, off) {
  for (i in 1:n) {
    r <- a[a$condition == cond & a$model == models[i], ]
    if (nrow(r) == 0) next                              # condition not run
    y <- ypos[i] + off
    segments(r$ci_low, y, r$ci_high, y, col = cols[cond], lwd = 2)
    points(r$accuracy, y, pch = 19, col = cols[cond], cex = 1)
  }
}
draw("hybrid", 0.15)
draw("direct", -0.15)

axis(1, at = seq(0, 1, 0.2))
axis(2, at = ypos, labels = models, las = 1, tick = FALSE)
mtext("Finding accuracy (17 in-scope facts)", side = 1, line = 1.9)
legend("bottomleft", legend = c("Hybrid", "Direct"), col = cols, pch = 19, lwd = 2,
       bty = "n", inset = c(0.01, 0.02))
dev.off()

writeLines(c(
  "\\begin{figure}[t]",
  "\\centering",
  "\\includegraphics[width=\\linewidth]{figure_accuracy.pdf}",
  "\\caption{Finding accuracy by model and condition, with 95\\% bootstrap intervals over the 17 in-scope facts. Each point is the mean of 9 answers (3 replicates $\\times$ 3 fact orders). Of the Gemini models, only Gemini 4 Argon was run in the direct condition.}",
  "\\label{fig:accuracy}",
  "\\end{figure}"), "figure_accuracy_snippet.tex")
cat("Wrote figure_accuracy.pdf and figure_accuracy_snippet.tex\n")

