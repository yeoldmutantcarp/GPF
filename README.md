# GPF — GitHub Pages Finder

GPF is a searchable directory for GitHub Pages sites. Live repository searches automatically verify every returned candidate and display only public, built Pages deployments.

## Open GPF

- **Website:** https://yeoldmutantcarp.github.io/GPF/
- **Download GPF Desktop (Electron EXE):** https://github.com/yeoldmutantcarp/GPF/releases/latest/download/GPF-Desktop.exe
- **Windows desktop releases:** https://github.com/YeOldMutantCarp/GPF/releases
- **Electron build status:** https://github.com/YeOldMutantCarp/GPF/actions/workflows/build-desktop.yml

The latest release is **GPF Electron v2.0.15**. It contains the single-file portable Windows Electron app `GPF-Desktop.exe`. The GPF logo is embedded in the executable and is also used for the app window and Windows taskbar/relaunch icon. The older `desktop-v1.x` releases are not the Electron build; use the download link above.

## Search modes

### Local catalogue

The website and desktop app include the current published snapshot at **data/sites.json**. The catalogue records its own counts and distinguishes Pages API-verified repositories from historical Common Crawl sightings. Catalogue searches work without making API requests.

### Live GitHub search

Live mode searches GitHub's public repository Search API just as before. You can restrict the initial candidate search to repositories tagged **topic:github-pages**, or untick that option to search more broadly. The topic is only a search hint; it is not used as proof that a repository is a Pages site.

After the repository search finishes, GPF automatically checks **every returned repository** with GitHub's Pages API. A result is displayed only when GitHub returns a configured Pages site, a valid `html_url`, a public site, and deployment status `built`. Repositories without Pages (HTTP 404), access-restricted sites, and sites that are not built are excluded. GPF never displays an unchecked repository as a website and never guesses a Pages URL from an owner/repository name. Matching cards retain a link to the source repository alongside the verified Pages link.

GitHub's repository Search API allows at most 100 returned repositories per page and 1,000 results for one query. GPF can retrieve up to 1,000 candidates. Pages verification uses one additional REST API request per candidate: GitHub's unauthenticated REST limit is 60 requests per hour, while authenticated requests generally allow 5,000 per hour. Therefore, checking a large result set may require saving an optional GitHub token before searching. If the API limit is reached, GPF stops checking, keeps showing only Pages sites already verified, and hides all unchecked candidates. The token is stored locally only after you choose **Save on this device**.

## Important coverage note

The often-mentioned **1,189,200** figure is an external estimate of technology-detected websites. It is not a public, complete download of every GitHub Pages URL, and it does not mean all 1,189,200 websites are already present in GPF or individually searchable here. The estimate may include sites using custom domains. GPF does not create fake entries to fill that gap.

The live API searches GitHub repositories that match your query; GitHub does not provide a single unrestricted endpoint that returns every currently published Pages website. The local catalogue is therefore a growing discovery index, not a guaranteed complete census of all Pages sites.

## Windows Electron app

GPF Desktop is built with Electron and electron-builder as a single-file portable Windows EXE. The current release workflow packages the site UI, the local catalogue, the Electron main/preload processes, and the custom Windows icon into the executable. The verified latest Electron release is v2.0.15 (built from commit `a913df54da3d179b005ae13e0c08051ece61e8e1`, which contains the Pages-only Live Search filtering).

The build regenerates a multi-resolution Windows ICO from the original GPF SVG logo. The ICO is copied outside Electron's ASAR archive so Windows can read it as a real file. The logo is applied in all the Windows places that accept an app icon:
- Embedded icon for the EXE file shown in File Explorer, Start, and shortcuts.
- Electron window icon shown on the app window.
- Windows taskbar identity and relaunch icon through the app's App User Model ID and BrowserWindow taskbar details.

To build it yourself, run **Actions → Build GPF Electron → Run workflow**. The free Windows GitHub Actions runner installs the build dependencies and publishes **GPF-Desktop.exe** as the latest release asset. You do not need Node.js on your own computer.

## Development

The public website is static HTML, CSS, and JavaScript hosted by GitHub Pages. The Electron desktop wrapper uses Node.js only in the build/runtime process.

- **index.html** — shared GPF user interface
- **assets/app.js** — catalogue and live-search behaviour
- **assets/styles.css** — responsive interface styling
- **assets/favicon.svg** — GPF vector logo
- **assets/favicon.svg** — original GPF vector logo used to generate the Windows icon
- **scripts/generate-icon.cjs** — creates and validates the multi-resolution Windows ICO during the build
- **build/icon.ico** — generated Windows app icon, also copied to the unpacked resources folder for Windows taskbar access
- **data/sites.json** — current indexed catalogue snapshot
- **electron/main.cjs** — Electron window, Windows taskbar identity, and local catalogue IPC
- **electron/preload.cjs** — secure renderer bridge for loading local catalogue
- **package.json** — Electron and electron-builder configuration
- **.github/workflows/deploy-pages.yml** — website deployment
- **.github/workflows/build-desktop.yml** — Windows Electron EXE build and release

See [LICENSE](LICENSE).
