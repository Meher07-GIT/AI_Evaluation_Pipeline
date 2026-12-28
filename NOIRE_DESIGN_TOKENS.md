# NOIRÉ — Extracted Official Design Tokens

**Official Template Reference:** `https://www.framer.com/marketplace/templates/noir-hotel/` (by Shohag)  
**Verified Live Preview Inspected:** `https://noirei.framer.website/` (read-only CSS token audit, 2026-12-28)  
**License Note:** No restricted photography, hotel imagery, or proprietary template files are redistributed. Only the visual design system tokens (color values, spacing, border radii, font family names, and breakpoint structure) are adapted to our original AI Evaluation Pipeline interface.

---

## 1. Exact Extracted Color Tokens

| Token | Hex / Value | Role in AI Evaluation Pipeline |
|---|---|---|
| Void / Deep Obsidian | `#0D0C0A` | Dark theme app background, light-mode high-contrast primary fills |
| Charcoal Base | `#16140F` (`#15130F`) | Dark sidebar / light-mode deep text |
| Dark Surface | `#1A1813` | Dark theme card surface, light-mode primary ink |
| Dark Elevated | `#221F19` | Dark theme elevated panel / hover surface |
| Parchment Ivory | `#F2EDE4` (`#F4EFE6`) | Light theme app background, dark theme primary ink |
| Warm Cream | `#F7F3EC` | Light theme elevated card surface |
| Soft Linen | `#EEE8DD` | Light theme subtle nested surface / table hover |
| Stone Border | `#C9C0B2` | Subtle hairline border / muted dark-theme secondary accent |
| Warm Taupe | `#A39C8F` | Secondary text on dark backgrounds |
| Deep Taupe | `#6B655A` | Secondary text on light backgrounds |
| Antique Brass Accent | `#B9966A` | Signature primary accent, active nav indicator, recommendation highlight |
| Deep Antique Brass | `#A6835A` | Accent hover / active state |
| Semantic Sage Green | `#6E8B6A` | Verified Correct / Evidence Supported / Completed |
| Semantic Terracotta Red | `#A65A4E` | Verified Incorrect / Evidence Conflict / Request Failed |
| Light Hairline Border | `#1A18131F` | `rgba(26, 24, 19, 0.12)` |
| Dark Hairline Border | `#F2EDE41F` | `rgba(242, 237, 228, 0.12)` |

---

## 2. Exact Extracted Typography

- **Display / Headings:** `"Boska", Georgia, "Times New Roman", serif` (weights `400`, `500`, `700`; tight display tracking `-0.02em` to `-0.03em`)
- **UI / Body / Forms:** `"Satoshi", "Inter", "Segoe UI", system-ui, sans-serif` (weights `300`, `400`, `500`, `700`)
- **Eyebrow / Metadata Labels:** Uppercase sans-serif, tracked `.14em` to `.22em`
- *Fallback note:* Because local `.venv` / offline environments must not depend on restricted font redistribution, `Boska` and `Satoshi` fall back cleanly to installed system serif (`Georgia`) and sans-serif (`Inter`, `Segoe UI`, `system-ui`). No proprietary font binaries are bundled or redistributed.

---

## 3. Radii, Motion & Responsive Breakpoints

- **Corner radii extracted:** `2px` (crisp editorial buttons, inputs, tags), `8px` (content panels), `999px` (pills where appropriate).
- **Breakpoints extracted:**
  - **Desktop:** `>= 1200px`
  - **Tablet:** `810px – 1199.98px` (plus `<= 1023.98px` compact tablet landscape)
  - **Mobile:** `0 – 809.98px`
- **Accessibility & Motion:** Respects `@media (prefers-reduced-motion: reduce)` and gates hover transitions inside `@media (hover: hover) and (pointer: fine)` so touch devices never get stuck hover states.
