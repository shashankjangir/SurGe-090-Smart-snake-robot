# Preserved Gen 3 transitions

- [Previous dashboard recording](previous-dashboard/transition.webm) captures both generation switches in the maintained website before integration. The [controller](previous-dashboard/generation-transition.js) is an exact source copy. The [styles](previous-dashboard/generation-transition.css) are the transition block copied from `backend/web_dashboard/static/components.css`.
- [Approved standalone preview](approved-preview/preview.html) opens offline and includes the 13-body CAD asset, the renderer, and both direction controls. [Preview recording](approved-preview/transition-demo.gif) shows the forward switch.

To restore the previous dashboard animation, replace `backend/web_dashboard/static/components/generation-transition.js` with the archived controller. In `backend/web_dashboard/static/components.css`, replace the block beginning `/* Snake-strike generation switch` and ending immediately before `/* endasset: generation-transition.css */` with the archived styles.
