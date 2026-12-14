# GPF — GitHub Pages Finder

GPF is a searchable directory and live GitHub repository finder for discovering websites that may be published with GitHub Pages.

## Open GPF

- **Website:** https://yeoldmutantcarp.github.io/GPF/
- **Windows desktop app (direct EXE):** https://github.com/YeOldMutantCarp/GPF/releases/latest/download/GPF-Desktop.exe
- **All desktop releases:** https://github.com/YeOldMutantCarp/GPF/releases
- **Build status:** https://github.com/YeOldMutantCarp/GPF/actions/workflows/build-desktop.yml

The desktop EXE is built by the repository's free Windows GitHub Actions runner. It does not require Node.js or a separate Python installation on the user's PC.

## Search modes

### Local catalogue

The website and desktop app include the current published snapshot at **data/sites.json**. The catalogue records its own counts and distinguishes Pages API-verified repositories from historical Common Crawl sightings. Catalogue searches work without making API requests.

### Live GitHub search

Live mode sends the entered search directly to GitHub's public repository Search API. You can choose to prioritise repositories tagged **topic:github-pages**, or untick that option to broaden the search. Results include a potential Pages URL and a link to the original repository. A live repository search result is a candidate: it does not prove that Pages is enabled, that the site is online, or that the guessed URL is correct.

GitHub's repository Search API allows at most 100 returned repositories per page and 1,000 results for one query. GPF can retrieve up to 1,000 results by reading the ten API pages. Unauthenticated GitHub search has a low rate limit, so a large search may take a while. A free optional GitHub token can increase the limit; GPF stores it locally only after you choose **Save on this device**.

## Important coverage note

The often-mentioned **1,189,200** figure is an external estimate of technology-detected websites. It is not a public, complete download of every GitHub Pages URL, and it does not mean all 1,189,200 websites are already present in GPF or individually searchable here. The estimate may include sites using custom domains. GPF does not create fake entries to fill that gap.

The live API searches GitHub repositories that match your query; GitHub does not provide a single unrestricted endpoint that returns every currently published Pages website. The local catalogue is therefore a growing discovery index, not a guaranteed complete census of all Pages sites.

## Desktop app

The desktop version is a native Windows application built with Python's standard Tkinter GUI and packaged as a single-file EXE with PyInstaller. It includes local catalogue search, live GitHub search, up to 1,000 live results per query, optional token support, and buttons to open the candidate website or repository in your browser.

To build it yourself, run the workflow manually from **Actions → Build GPF Desktop → Run workflow**, or push a change to **desktop/** or **data/sites.json**. The workflow publishes the EXE as a downloadable release asset.

## Development

The website is static HTML, CSS, and JavaScript and is hosted using GitHub Pages. No Node.js build step is required.

- **index.html** — website page
- **assets/app.js** — catalogue and live-search behaviour
- **assets/styles.css** — responsive interface styling
- **data/sites.json** — current indexed catalogue snapshot
- **desktop/gpf_desktop.py** — native Windows desktop app
- **.github/workflows/deploy-pages.yml** — website deployment
- **.github/workflows/build-desktop.yml** — Windows EXE build and release

See [LICENSE](LICENSE).
