# analysis_5_fact_grid_arrows.R  (2026-11-29)
# Makes figure_fact_grid_arrows.pdf: the per-fact grid with
#  - larger text (about 1 pt larger when included at \linewidth),
#  - no colour legend and no caption inside the PDF (the caption is in the LaTeX),
#  - an arrow by each fact: up = reference finding mitigating; down = not mitigating or undetermined.
# Base R only. Set the working directory to this folder, then Source.

fl <- read.csv("fact_level_v2.csv", stringsAsFactors = FALSE)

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
meta <- unique(fl[, c("fact_id", "factor_subtype", "judgment_row", "ref_finding")])
if (any(duplicated(meta$fact_id))) stop("a fact has more than one reference finding")
meta <- meta[match(rownames(pd), meta$fact_id), ]
ord <- order(rowMeans(pd), decreasing = FALSE)   # hardest for direct at the top
pd <- pd[ord, , drop = FALSE]; ph <- ph[ord, , drop = FALSE]; meta <- meta[ord, ]
labs <- paste0(meta$fact_id, " ", gsub("_", " ", meta$factor_subtype),
               ifelse(meta$judgment_row == 1, " *", ""))
up <- meta$ref_finding == "mitigating"
print(data.frame(fact = meta$fact_id, ref = meta$ref_finding, arrow = ifelse(up, "up", "down")))

M <- cbind(pd, ph); nr <- nrow(M); nc <- ncol(M)
pdf("figure_fact_grid_arrows.pdf", width = 8.4, height = 4.1)
par(mar = c(0.2, 16, 4.9, 0.5), xpd = NA)
count_cols <- c("#B2182B", "#D6604D", "#EF8A7C", "#F7B6A8",
                "#FFF3A8", "#FFE066", "#F2C200",
                "#B7E1A1", "#66BD63", "#1A7F37")
dark_cell <- c(0, 1, 8, 9)
plot(NA, xlim = c(0.5, nc + 1.0), ylim = c(nr + 0.5, 0.5), axes = FALSE, xlab = "", ylab = "")
for (i in 1:nr) for (j in 1:nc) {
  xx <- j + ifelse(j > length(gpt), 0.5, 0)
  k <- round(M[i, j] * 9)
  rect(xx - 0.5, i - 0.5, xx + 0.5, i + 0.5, col = count_cols[k + 1], border = "white")
  text(xx, i, sprintf("%d/9", k), cex = 0.82, col = ifelse(k %in% dark_cell, "white", "black"))
}
xs <- c(1:length(gpt), (length(gpt) + 1):nc + 0.5)
mtext(rep(short[gpt], 2), side = 3, at = xs, line = 0.2, cex = 0.87, las = 2, adj = 0)
mtext("Direct", side = 3, at = mean(xs[1:length(gpt)]), line = 3.3, font = 2, cex = 1.0)
mtext("Hybrid", side = 3, at = mean(xs[(length(gpt) + 1):nc]), line = 3.3, font = 2, cex = 1.0)
axis(2, at = 1:nr, labels = labs, las = 1, tick = FALSE, cex.axis = 0.87, line = 0.9)
# arrows between the labels and the grid (y axis runs downward: smaller y is higher)
ax <- 0.05
for (i in 1:nr) {
  if (up[i]) arrows(ax, i + 0.3, ax, i - 0.3, length = 0.05, lwd = 1.2)
  else       arrows(ax, i - 0.3, ax, i + 0.3, length = 0.05, lwd = 1.2)
}
dev.off()
cat("Wrote figure_fact_grid_arrows.pdf\n")
