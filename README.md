# Footy Manager — browser prototype

A mobile-first, installable Progressive Web App (PWA) for the supplied AFL simulation engine. It includes a service worker that caches the app files and the Pyodide 0.27.7 runtime as they are downloaded, allowing repeat visits and gameplay offline after a successful online setup.

## Files

- `index.html` — browser interface and Pyodide bootstrap
- `afl_sim_all_in_one.py` — the original engine, copied unchanged
- `web_api.py` — thin Python adapter that calls the engine and returns browser-friendly data
- `manifest.webmanifest` — installable app metadata
- `sw.js` — offline caching for the app, Python files and Pyodide runtime
- `icon.svg`, `icon-192.png`, `icon-512.png` — app icons

## Run locally

You need Python 3 installed. Put all three application files in the same folder, then run:

```bash
python -m http.server 8000
```

Open <http://localhost:8000> in a modern browser. Do not open `index.html` directly from the file system: Pyodide must fetch the Python files over HTTP(S).

The first load downloads Pyodide 0.27.7 from its official CDN and may take a little while. Keep the page open and online until the game has loaded successfully; the service worker caches the app files and Pyodide assets as they are requested. The first visit must be online. After that, reopen the installed app once while online to confirm the runtime has been cached before relying on offline play.

## Play

1. Choose one of the six engine styles and create a league.
2. Before each round, choose up to two tactical modifiers.
3. Review the round results and ladder.
4. After the home-and-away season, choose finals modifiers. Your selection is reused for every finals match involving your club.
5. Complete the off-season. You can enter a style decision, training focuses and list/contract choices; leave fields blank to let the engine use its existing defaults or automatic decisions.
6. Use **Preview off-season decisions** to see the engine-generated numbered lists before confirming your choices. Save and load from the buttons in the header. Saves are versioned and stored in this browser's local storage.

## Install on Android and use offline

1. Publish the entire folder to a static HTTPS host. A free public GitHub Pages repository is one option; no paid plan or custom domain is required.
2. Open the published site in Chrome on Android while online.
3. Wait until the Python engine finishes loading and the game screen is available. The service worker caches the app files and the Pyodide runtime as they are downloaded.
4. Use the **Install app** button if Chrome offers it, or Chrome's menu → **Install app** / **Add to Home screen**.
5. Open the installed app once while still online, then test by switching to airplane mode and reopening it.

Offline use depends on the initial online load completing and the browser retaining the cached runtime. Browser storage can be cleared by Android/browser cleanup, and a new app version may need an online visit to update. The save slot is stored in that browser's local storage; it is not automatically synchronised between devices. The app has not yet been end-to-end tested on a physical Android phone, so treat the airplane-mode test as an essential check.

The site must be served over HTTPS (or localhost during development) for installation and service workers. Opening `index.html` directly from the file manager will not enable PWA/offline features.

## Scope and known engine limitations

The browser does not add game rules. The original engine still determines player ratings, lineups, match outcomes, ladders, finals, ageing, training, contracts, free agency, draft order and salary-cap lodgement.

The supplied engine explicitly does not yet include trades, injuries, fatigue, persistent saving, choosing your own matchday 18 or choosing your own draft picks. This prototype does not implement those features. The save/load buttons are browser-side storage of the Python game state; they do not modify the engine file.

The off-season screen collects the engine's existing text-style decisions into fields. **Preview off-season decisions** runs the original deterministic off-season against a copy of the current state and prints the numbered lists, so you can inspect them before committing. Re-preview after changing choices; the final run uses the same engine path and seed. This is a functional first browser pass, not a redesigned list-management system.

## Engine integrity

`afl_sim_all_in_one.py` is copied byte-for-byte from the uploaded source. Changes to the game engine should be made in that file only with the user's approval. `web_api.py` is an adapter, not a replacement simulation.
