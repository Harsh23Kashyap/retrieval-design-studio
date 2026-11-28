# Interface review — 28 November 2026

The review used the actual static application and supported native in-app browser control. It did not use a headless browser. The local fixtures add axe-core 4.10.3 on the same origin and scan the whole document without app-element exclusions. Fixtures, raw audit output and screenshots remain in the ignored `website/qa/` directory.

## Observed application behavior

- All 24 workload/cohort windows reached request 128 without a trace error. All 24 composition combinations and all 24 data-table Inspect buttons were exercised.
- Both selectors, all three frozen budget buttons, the continuous descriptive budget control and the declined Streaming/upper/minimum-budget state were checked. The declined alternative stays distinguishable from an accepted selection.
- All three timing repeats retained the same request query ID in the inspected case and showed different recorded measurements. Trace Play/Pause, manual request selection, motion off/on and the finite hero Replay were exercised.
- All four methods disclosures and the measured-data table were opened. At native 1440, 768 and 390 CSS-pixel widths the document width matched the viewport. The 390-pixel page also fit at 200% toolbar text scale, including all four open disclosures and the table's internal horizontal scrolling.
- A real JSON download was read back as `retrieval-design-test-01-recurring.json` and parsed with the expected decision/evidence keys. Copy displayed its acknowledgement, but the browser's clipboard readback did not contain verifiable JSON; clipboard contents are **unverified**. Save JSON is the checked route.
- On fresh local origins, temporarily removing `data.json` produced Retry results; restoring it and retrying returned to request 128. Removing one timing file similarly produced Retry timing file and recovered after restoration. Both files were restored before rebuilding.
- The source dialog loaded the application's explicit `ui-page-styles` stylesheet rather than extension CSS. A temporary 3px CSS outline applied with Ctrl+Enter; Cancel removed it, and changing a workload after Cancel still worked. Shift+Tab reached Back, and Enter closed the dialog. Back remained inside a 390-pixel viewport at 200% text scale.

## Findings and corrections

The first visible WYSIWYG audit found two rule failures: the Heading level select relied on its title, and the editing tools lacked a named landmark. The select now has an explicit accessible name, and the editing bar is a named region. Its light-bar hint was darkened to `#536273`; dark-on-light native selects, nonshrinking SVGs, wrapping headers and 44px utility targets were also checked in the implementation.

Screenshot inspection found retrieval-layer labels hidden by later SVG plates. The labels were moved into a separate callout margin. Frontier markers were stretched into ellipses by the chart's nonuniform SVG scaling; round CSS markers now use the same measured percentage coordinates over the SVG grid and curve. The composer and native table remain the keyboard routes for every design. These presentation changes do not alter results or selectors.

The final Chrome screenshots confirm all four callouts fit on a 390-pixel phone at 200% text, with the rightmost label ending at 355.62 pixels. A chart click changed the inspected design without changing the selector's accepted design; the highlighted marker measured 14×14 pixels. The budget label now has a 10-pixel gap above the plot, keeping 100%-recall markers visible. A maximum-scale check also found min-content overflow at 250%; grid/flex children and long technical words now wrap. Actual-page document widths are 1440, 768 and 390 pixels at 100%, and 390 pixels at both 200% and 250%. The enlarged checks included the table and all four open disclosures.

The first whole-document default scan reported zero violations, 40 passing rules and 10 contrast-incomplete nodes. The 390-pixel/200% scan with table and all disclosures open reported zero violations, 46 passing rules and 126 contrast-incomplete nodes. The open source dialog reported zero violations, 20 passing rules and one contrast-incomplete node. Those were observations before the final callout/marker/editor fixes, not final scans of the changed page. Contrast-incomplete nodes require manual review; they are not automatic passes.

Flat-color relative-luminance checks give 13.09:1 for body ink on the page, 5.50:1 for secondary text on the page, 4.95:1 for secondary text on the panel, 7.83:1 for selection ink on the panel, and 6.25:1 for the editor hint on white. Source inactive text is 6.66:1 on its main dark surface and the line-number gutter is 7.13:1 on its darker surface. The control-border contrast against the panel is 3.14:1. These arithmetic checks do not resolve clipped/overlapping nodes or composite backgrounds by themselves.

## Final whole-document scans

These scans cover the interface published at `5e4e0abc995dbd146e2aaac00244639df60811e5`, before the later cold-font correction and one additional editor-row sizing rule. The installed Merlin extension injects its own shadow document, which remains included in every scan. Three views report two failing rules confined to that injected document: two unnamed Merlin buttons and its missing HTML language. The application was not changed to suppress an unrelated extension, and the scan used no exclusions.

| Final view | Text scale / viewport | Application-target violations | Whole-document violations | Passing rules | Contrast-incomplete nodes |
| --- | --- | ---: | --- | ---: | ---: |
| Default page | 100% / 1440×1000 | 0 | 2 rules, 3 Merlin nodes | 42 | 13 |
| Visible WYSIWYG tools | 100% / 1440×1000 | 0 | 2 rules, 3 Merlin nodes | 44 | 13 |
| Table and four disclosures open | 200% / 390×844 | 0 | 2 rules, 3 Merlin nodes | 48 | 139 |
| Native source dialog open | 100% / 1440×1000 | 0 | 0 | 20 | 1 |

The first three also retain one `frame-tested` incomplete item for the extension. None reported an uncaught application error. The source dialog makes the background inert, which changes the active scan population; its count is not a second whole-page pass for the background. Text scale was read back explicitly because the tool persists the preference across navigations. At 390 pixels/200%, Source → Styles returned the actual 25,042-character page stylesheet including the new marker rules, and Back ended at 225.34 pixels. Cancel restored the application controls. Text scale and the temporary viewport override were reset after review.

A later shared-editor review added an explicit `min-width: 0` to the already wrapping first row. Native measurement at 390 pixels/200% confirmed Source at x20–127.46, Save at x133.46–212.84, Download at x218.84–356.55 and Cancel at x20–125.75 on the next row. All four actions remained inside the viewport. Cancel restored enabled application controls, and the text scale/viewport were reset. This targeted geometry check is separate from the earlier whole-document scans.

## Coverage boundaries

Native keyboard/name-role-value and automated axe coverage were performed; an actual spoken VoiceOver or NVDA session was not. The copy acknowledgement does not prove clipboard contents: the automation backend's virtual clipboard was empty on read/paste, while the checked JSON download parsed successfully. Manual contrast review and flat-color arithmetic cover the documented palette, but the large set of clipped/overlapped contrast-incomplete nodes is retained rather than declared automatically resolved. Hosted PageSpeed, remote CI and deployment are separate evidence states and are recorded only after publication.

## Hosted performance review

The first deployment at `5e4e0abc995dbd146e2aaac00244639df60811e5` passed [the build and Pages workflow](https://github.com/Harsh23Kashyap/retrieval-design-studio/actions/runs/46086392584). All 41 hosted website files matched their local SHA-256 hashes. A hosted Chrome check loaded all 24 measured designs and replayed Long tail/cohort 6 through request 128. The live 390-pixel page also fit at 200% text with its table and all four disclosures open.

The [first official PageSpeed report](https://pagespeed.web.dev/analysis/https-harsh23kashyap-github-io-retrieval-design-studio/0ypn3ka7x4hhj3r09fd9uk?form_factor=mobile), captured 28 November 2026 at 05:41 GMT+5:30, scored mobile performance 88 and desktop 100. Both had 100 accessibility, best practices and SEO. Mobile FCP/LCP were 0.9 seconds, TBT 0 ms, CLS 0.233 and Speed Index 2.6 seconds; desktop FCP/LCP were 0.3 seconds, TBT 0 ms, CLS 0.008 and Speed Index 0.4 seconds. The report had no Chrome UX field data.

The report identified the retrieval diagram as the shifted element. Local font-geometry fixtures isolated a change in the preceding heading's line count: the unadjusted Arial fallback wrapped at 412 pixels while Bricolage did not. A locally available bold fallback now uses `size-adjust: 81.690950%`, derived from the same title's unspaced 42-pixel glyph widths (388.9765625 / 476.15625). Its line breaks and the diagram's top coordinate now match the custom font at both 390 and 412 pixels. This uses the browser's [font-size adjustment mechanism](https://web.dev/articles/css-size-adjust); it does not hide the page while loading. Local font availability varies, so this geometry check alone is not a universal CLS guarantee.

The [second official report](https://pagespeed.web.dev/analysis/https-harsh23kashyap-github-io-retrieval-design-studio/tzo0f5ebdo0m4vnlu8j3s0?form_factor=mobile), captured at 05:52:43 GMT+5:30 on the same date, tested implementation `eee64feecb11ce8828293e73a6ac8ad8cfa8cfd8` after the font and editor fixes. Mobile CLS fell from 0.233 to 0 and performance rose from 88 to 98. The linked [desktop view](https://pagespeed.web.dev/analysis/https-harsh23kashyap-github-io-retrieval-design-studio/tzo0f5ebdo0m4vnlu8j3s0?form_factor=desktop) remained at 100. Both had 100 accessibility, best practices and SEO.

| Mode | Performance | FCP | LCP | TBT | CLS | Speed Index |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Mobile, slow 4G / emulated Moto G Power | 98 | 0.9 s | 0.9 s | 0 ms | 0 | 4.0 s |
| Desktop, custom throttling | 100 | 0.3 s | 0.3 s | 0 ms | 0.008 | 0.4 s |

These are single-session Lighthouse 13.6.0 lab observations, not field measurements or a spoken-screen-reader certification. No Chrome UX field data was available. The report retains a cache-lifetime opportunity of 147 KiB. The scores and Speed Index vary between runs; the before/after reports are both preserved rather than selecting repeated favorable runs. This documentation update does not change the tested website assets.
