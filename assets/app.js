(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const state = {mode:"catalogue",catalogue:[],metadata:{},filtered:[],liveCandidates:[],liveResults:[],page:1,pageSize:24,liveTotal:0,pagesTotal:0,pagesChecked:0,pagesErrors:0,controller:null,runId:0,busy:false,token:"",rateRemaining:null};
  const categoryNames={games:"Games",tools:"Tools & apps",portfolio:"Portfolios",education:"Education",art:"Art & design",documentation:"Documentation",other:"Other"};
  const escapeHtml=value=>String(value==null?"":value).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const safeUrl=value=>{try{const u=new URL(value);return u.protocol==="https:"||u.protocol==="http:"?u.href:""}catch(_){return""}};
  const categoryOf=site=>{const words=[site.name,site.full_name,site.description,site.language].concat(site.topics||[]).join(" ").toLowerCase();if(/game|gaming|minecraft|playable|arcade/.test(words))return"games";if(/portfolio|personal website|developer profile|resume|cv /.test(words))return"portfolio";if(/education|course|learn|tutorial|school|study/.test(words))return"education";if(/art|design|drawing|illustration|creative|font|theme/.test(words))return"art";if(/docs|documentation|wiki|guide|reference/.test(words))return"documentation";if(/tool|generator|converter|calculator|editor|utility|app/.test(words))return"tools";return"other"};
  function setStatus(message,kind){$("statusText").textContent=message;$("statusDot").className="status-dot"+(kind?" "+kind:"")}
  function updateStats(){const m=state.metadata||{};$("catalogueCount").textContent=Number(m.catalogue_count||state.catalogue.length).toLocaleString();$("verifiedCount").textContent=Number(m.verified_count||0).toLocaleString();$("crawlCount").textContent=Number(m.commoncrawl_site_count||0).toLocaleString();$("rateRemaining").textContent=state.rateRemaining==null?"—":String(state.rateRemaining)}
  function switchMode(mode){
    state.mode=mode;
    document.querySelectorAll(".mode-tab").forEach(b=>{
      const active=b.dataset.mode===mode;
      b.classList.toggle("active",active);
      b.setAttribute("aria-selected",active?"true":"false");
    });
    $("searchButton").innerHTML=mode==="live"?"Search public repositories <span>→</span>":"Search catalogue <span>→</span>";
    $("liveOptions").hidden=mode!=="live";
    $("limitField").hidden=mode!=="live";
    $("resultsTitle").textContent=mode==="live"?"Verified GitHub Pages sites":"Explore the catalogue";
    $("resultsSubtitle").textContent=mode==="live"?"Public repositories are checked automatically. Only public, built GitHub Pages sites appear here.":"Search the local index instantly, including Pages-verified entries and historical crawl sightings.";
    $("quickFilters").hidden=mode==="live";
    $("categorySelect").disabled=mode==="live";
    $("languageSelect").disabled=mode==="live";
    if(mode==="catalogue")applyCatalogue();else renderLive();
  }
  function sortSites(items){const sort=$("sortSelect").value;const copy=items.slice();if(sort==="stars")copy.sort((a,b)=>Number(b.stars||b.stargazers_count||0)-Number(a.stars||a.stargazers_count||0));if(sort==="updated")copy.sort((a,b)=>new Date(b.updated_at||b.pushed_at||0)-new Date(a.updated_at||a.pushed_at||0));if(sort==="name")copy.sort((a,b)=>String(a.name||a.full_name||"").localeCompare(String(b.name||b.full_name||"")));return copy}
  function applyCatalogue(){if(state.mode!=="catalogue")return;const q=$("searchInput").value.trim().toLowerCase(),category=$("categorySelect").value,language=$("languageSelect").value;const items=state.catalogue.filter(site=>{const hay=[site.name,site.full_name,site.description,site.language,site.pages_url,site.homepage].concat(site.topics||[]).join(" ").toLowerCase();return(!q||hay.includes(q))&&(category==="all"||categoryOf(site)===category)&&(!language||site.language===language)});state.filtered=sortSites(items);state.page=1;renderCatalogue()}
  function card(site,live){
    const name=escapeHtml(site.name||site.full_name||"Untitled repository");
    const description=escapeHtml(site.description||"No repository description was provided.");
    const pageStatus=site.pagesCheckStatus||"unverified";
    const badge=live?(pageStatus==="ready"?"PAGES BUILD READY":pageStatus==="no_pages"?"NO PAGES SITE":pageStatus==="not_ready"?"PAGES NOT READY":pageStatus==="checking"?"CHECKING PAGES":"UNVERIFIED CANDIDATE"):(site.source==="common_crawl"?"CRAWL SIGHTING":site.online?"PAGES VERIFIED":"DIRECTORY");
    const avatar=escapeHtml(String(site.name||"G").slice(0,1).toUpperCase());
    const stars=Number(site.stars||site.stargazers_count||0).toLocaleString();
    const lang=escapeHtml(site.language||"Language unknown");
    const date=site.updated_at||site.pushed_at;
    const when=date?new Date(date).toLocaleDateString():"Date unknown";
    const url=safeUrl(live?site.verifiedPagesUrl:(site.pages_url||site.homepage||""));
    const repo=safeUrl(site.html_url);
    const tag=live?"Live repository":categoryNames[categoryOf(site)];
    let siteAction="";
    if(live){
      if(pageStatus==="ready"&&url){
        siteAction='<a class="primary-link" href="'+escapeHtml(url)+'" target="_blank" rel="noopener">Open verified site ↗</a>';
      }else if(pageStatus==="no_pages"){
        siteAction='<span class="page-link-unavailable">No Pages site reported</span>';
      }else if(pageStatus==="checking"){
        siteAction='<button class="check-pages-action" type="button" disabled>Checking Pages…</button>';
      }else if(pageStatus==="not_ready"){
        siteAction='<span class="page-link-unavailable">Deployment: '+escapeHtml(site.pagesDeploymentStatus||"not built")+'</span><button class="check-pages-action" type="button" data-check-pages="'+escapeHtml(site.full_name)+'">Check again</button>';
      }else if(pageStatus==="error"){
        siteAction='<button class="check-pages-action" type="button" data-check-pages="'+escapeHtml(site.full_name)+'">Retry Pages check</button>';
      }else{
        siteAction='<button class="check-pages-action" type="button" data-check-pages="'+escapeHtml(site.full_name)+'">Check Pages ↗</button>';
      }
    }else if(url){
      siteAction='<a class="primary-link" href="'+escapeHtml(url)+'" target="_blank" rel="noopener">Open site ↗</a>';
    }
    const detail=live&&site.pagesCheckMessage?'<span class="pages-check-note">'+escapeHtml(site.pagesCheckMessage)+'</span>':"";
    return '<article class="site-card"><div class="card-top"><div class="card-avatar">'+avatar+'</div><span class="card-kind">'+badge+'</span></div><h3>'+name+'</h3><p>'+description+'</p><div class="card-meta"><span>★ '+stars+'</span><span>'+lang+'</span><span>Updated '+escapeHtml(when)+'</span>'+detail+'</div><div class="card-bottom"><span class="card-tag">'+escapeHtml(tag)+'</span><div class="card-actions">'+(repo?'<a href="'+escapeHtml(repo)+'" target="_blank" rel="noopener">Repository ↗</a>':"")+siteAction+'</div></div></article>';
  }
  function renderCatalogue(){const end=Math.min(state.page*state.pageSize,state.filtered.length),visible=state.filtered.slice(0,end);$("resultsGrid").innerHTML=visible.map(s=>card(s,false)).join("");$("emptyState").hidden=state.filtered.length!==0;$("loadMore").hidden=end>=state.filtered.length;$("loadMore").textContent="Load more results ↓";$("resultCount").textContent=state.filtered.length.toLocaleString()+" MATCHES";$("pageNote").textContent="Showing "+end.toLocaleString()+" of "+state.filtered.length.toLocaleString()+" catalogue records";setStatus("Local search is ready. No API calls are needed for catalogue searches.","ok")}
  function renderLive(){
    if(state.mode!=="live")return;
    const results=sortSites(state.liveResults);
    const end=Math.min(state.page*state.pageSize,results.length);
    $("resultsGrid").innerHTML=results.slice(0,end).map(s=>card(s,true)).join("");
    $("loadMore").hidden=end>=results.length;
    $("loadMore").textContent="Show more verified Pages ↓";
    $("resultCount").textContent=results.length.toLocaleString()+" VERIFIED PAGES";
    if(state.busy){
      $("emptyState").hidden=true;
      if(!results.length){
        $("resultsGrid").innerHTML='<div class="loading-card">'+(state.pagesTotal?"Checking repositories for public GitHub Pages sites…":"Searching public repositories…")+'</div>';
      }
      if(state.pagesTotal){
        $("pageNote").textContent="Checked "+state.pagesChecked.toLocaleString()+" of "+state.pagesTotal.toLocaleString()+" repositories · "+results.length.toLocaleString()+" Pages sites found so far.";
      }else{
        $("pageNote").textContent="Searching GitHub public repositories. Results will be filtered to verified Pages sites.";
      }
    }else if(!results.length){
      $("emptyState").hidden=false;
      const title=$("emptyState").querySelector("h3");
      const description=$("emptyState").querySelector("p");
      if(state.pagesTotal){
        if(state.pagesChecked<state.pagesTotal){
          title.textContent="Pages verification could not finish";
          description.textContent="GitHub stopped verification before every repository was checked. No unverified repositories are displayed. Add a GitHub token or try again after the API limit resets.";
        }else{
          title.textContent="No GitHub Pages sites found";
          description.textContent="GPF checked "+state.pagesChecked.toLocaleString()+" public repositories and did not find a public, built Pages deployment among them.";
        }
      }else{
        title.textContent="No matching repositories found";
        description.textContent="Try a broader search or clear the topic filter.";
      }
      $("pageNote").textContent=state.pagesTotal?"Checked "+state.pagesChecked.toLocaleString()+" of "+state.pagesTotal.toLocaleString()+" repositories.": "No repositories were returned for this search.";
    }else{
      $("emptyState").hidden=true;
      $("pageNote").textContent="Showing "+end.toLocaleString()+" of "+results.length.toLocaleString()+" verified Pages sites · checked "+state.pagesChecked.toLocaleString()+" of "+state.pagesTotal.toLocaleString()+" public repositories.";
    }
  }
  function mapRepo(repo){return{name:repo.name,full_name:repo.full_name,description:repo.description||"",language:repo.language,stars:repo.stargazers_count||0,forks:repo.forks_count||0,updated_at:repo.pushed_at||repo.updated_at,topics:repo.topics||[],html_url:repo.html_url,pages_url:"",verifiedPagesUrl:"",pagesCheckStatus:"unverified",pagesCheckMessage:"",online:false,source:"live_search_candidate"}}
  function delay(ms,signal){return new Promise((resolve,reject)=>{const id=setTimeout(resolve,ms);signal.addEventListener("abort",()=>{clearTimeout(id);reject(new DOMException("Aborted","AbortError"))},{once:true})})}
  async function liveSearch(){
    if(state.busy)return;
    const runId=++state.runId;
    const input=$("searchInput").value.trim();
    const pagesOnly=$("pagesOnly").checked;
    let query=input?input:(pagesOnly?"topic:github-pages":"github.io");
    if(input)query+=" in:name,description,readme";
    if(input&&pagesOnly&&!/\\btopic:github-pages\\b/i.test(query))query+=" topic:github-pages";
    const limit=Math.max(100,Math.min(1000,Number($("limitSelect").value)||1000));
    const maxPages=Math.ceil(limit/100);
    const sort=$("sortSelect").value;
    const controller=new AbortController();
    state.controller=controller;
    state.busy=true;
    state.liveCandidates=[];
    state.liveResults=[];
    state.liveTotal=0;
    state.pagesTotal=0;
    state.pagesChecked=0;
    state.pagesErrors=0;
    state.page=1;
    $("cancelSearch").hidden=false;
    $("progressTrack").hidden=false;
    $("progressBar").style.width="0%";
    $("progressText").textContent="Searching repositories…";
    $("emptyState").hidden=true;
    $("resultsGrid").innerHTML='<div class="loading-card">Connecting to GitHub public repository search…</div>';
    $("resultCount").textContent="0 VERIFIED PAGES";
    $("pageNote").textContent="Public repositories are candidates only. GPF will check every returned repository for Pages.";
    setStatus("Searching GitHub public repositories: "+query,"busy");
    const unique=new Map();
    try{
      for(let page=1;page<=maxPages;page++){
        if(runId!==state.runId)break;
        if(page>1)await delay(state.token?2200:6200,controller.signal);
        const params=new URLSearchParams({q:query,per_page:"100",page:String(page)});
        if(sort==="stars"||sort==="updated"){
          params.set("sort",sort);
          params.set("order","desc");
        }
        const headers={Accept:"application/vnd.github+json"};
        if(state.token)headers.Authorization="Bearer "+state.token;
        const response=await fetch("https://api.github.com/search/repositories?"+params.toString(),{headers,signal:controller.signal});
        const remaining=response.headers.get("X-RateLimit-Remaining");
        if(remaining!==null){
          state.rateRemaining=Number(remaining);
          updateStats();
        }
        if(!response.ok){
          let message="GitHub Search API returned HTTP "+response.status+".";
          if(response.status===403||response.status===429)message="GitHub search rate limit reached. Wait for the limit to reset or add an optional GitHub token.";
          else if(response.status===422)message="GitHub did not accept that search. Try fewer words or remove special characters.";
          throw new Error(message);
        }
        const data=await response.json();
        state.liveTotal=Number(data.total_count||0);
        (data.items||[]).forEach(repo=>{
          if(repo.full_name&&!unique.has(repo.full_name.toLowerCase())){
            unique.set(repo.full_name.toLowerCase(),mapRepo(repo));
          }
        });
        state.liveCandidates=Array.from(unique.values());
        $("progressBar").style.width=Math.round(page/maxPages*40)+"%";
        $("progressText").textContent="Repository search "+page+" / "+maxPages;
        $("pageNote").textContent="Found "+state.liveCandidates.length.toLocaleString()+" public repository candidates. Pages verification starts when repository search finishes.";
        setStatus("Found "+state.liveCandidates.length.toLocaleString()+" public repositories so far…","busy");
        if(!(data.items||[]).length||unique.size>=limit||page*100>=Math.min(state.liveTotal,1000))break;
      }
      if(runId!==state.runId)return;
      const candidates=Array.from(unique.values()).slice(0,limit);
      state.liveCandidates=candidates;
      state.pagesTotal=candidates.length;
      if(!candidates.length){
        setStatus("GitHub returned no public repositories matching this search.","ok");
        return;
      }
      $("progressBar").style.width="40%";
      $("progressText").textContent="Checking Pages 0 / "+candidates.length;
      setStatus("Repository search finished. Checking each of the "+candidates.length.toLocaleString()+" repositories for GitHub Pages…","busy");
      const stopped=await verifyAllPages(candidates,runId,controller.signal);
      if(stopped&&stopped.name==="AbortError")throw stopped;
      if(runId!==state.runId)return;
      if(stopped&&stopped.rateLimited){
        const reset=stopped.resetAt?new Date(stopped.resetAt*1000).toLocaleTimeString():"later";
        setStatus("GitHub limited Pages verification after "+state.pagesChecked.toLocaleString()+" checks. Only "+state.liveResults.length.toLocaleString()+" confirmed Pages sites are shown. Try again after "+reset+" or save a GitHub token to check more repositories.","error");
      }else if(stopped&&stopped.invalidToken){
        setStatus("GitHub rejected the saved token. Clear it or replace it, then search again. Only verified Pages sites are shown.","error");
      }else if(state.pagesErrors){
        setStatus("Finished checking "+state.pagesChecked.toLocaleString()+" repositories. Found "+state.liveResults.length.toLocaleString()+" public, built Pages sites; "+state.pagesErrors.toLocaleString()+" checks failed and were excluded.","");
      }else{
        setStatus("Finished. Checked all "+state.pagesChecked.toLocaleString()+" repositories and found "+state.liveResults.length.toLocaleString()+" public, built GitHub Pages sites.","ok");
      }
      $("progressBar").style.width=stopped?"": "100%";
      $("progressText").textContent=state.pagesChecked+" / "+state.pagesTotal+" checked";
      renderLive();
    }catch(error){
      if(error&&error.name==="AbortError"){
        setStatus("Search cancelled. Only Pages sites verified so far are displayed.","");
      }else{
        setStatus(error.message||"Live search failed. Please try again.","error");
      }
      if(!state.liveResults.length&&state.pagesTotal===0){
        $("resultsGrid").innerHTML="";
      }
    }finally{
      if(runId===state.runId){
        state.busy=false;
        state.controller=null;
        $("cancelSearch").hidden=true;
        $("progressTrack").hidden=true;
        $("progressText").textContent="";
        renderLive();
      }
    }
  }

  async function checkRepositoryPages(site,signal){
    const pieces=String(site.full_name||"").split("/");
    if(pieces.length!==2)return false;
    const headers={Accept:"application/vnd.github+json"};
    if(state.token)headers.Authorization="Bearer "+state.token;
    const response=await fetch("https://api.github.com/repos/"+encodeURIComponent(pieces[0])+"/"+encodeURIComponent(pieces[1])+"/pages",{
      headers,
      signal,
      cache:"no-store"
    });
    const remaining=response.headers.get("X-RateLimit-Remaining");
    if(remaining!==null){
      state.rateRemaining=Number(remaining);
      updateStats();
    }
    if(response.status===404)return false;
    if(response.status===403||response.status===429){
      const error=new Error("GitHub REST API rate limit reached or Pages access was restricted.");
      error.rateLimited=true;
      error.resetAt=Number(response.headers.get("X-RateLimit-Reset")||0)||null;
      throw error;
    }
    if(response.status===401){
      const error=new Error("The saved GitHub token was rejected.");
      error.invalidToken=true;
      throw error;
    }
    if(!response.ok)return {error:true};
    const data=await response.json();
    const actualUrl=safeUrl(data.html_url);
    const deployment=String(data.status||"unknown").toLowerCase();
    if(data.public===false||deployment!=="built"||!actualUrl)return false;
    site.verifiedPagesUrl=actualUrl;
    site.pages_url=actualUrl;
    site.pagesDeploymentStatus=deployment;
    site.pagesCheckStatus="ready";
    site.source="verified_github_pages";
    site.online=true;
    return true;
  }

  async function verifyAllPages(candidates,runId,signal){
    let cursor=0;
    let stopped=null;
    const worker=async()=>{
      while(!stopped&&cursor<candidates.length&&runId===state.runId){
        const site=candidates[cursor++];
        try{
          const verified=await checkRepositoryPages(site,signal);
          if(runId!==state.runId)return;
          state.pagesChecked++;
          if(verified===true)state.liveResults.push(site);
          else if(verified&&verified.error)state.pagesErrors++;
        }catch(error){
          if(error&&error.name==="AbortError"){
            stopped=error;
            return;
          }
          if(error&&(error.rateLimited||error.invalidToken)){
            stopped=error;
            return;
          }
          state.pagesChecked++;
          state.pagesErrors++;
        }
        renderLive();
        const pct=state.pagesTotal?40+Math.round(state.pagesChecked/state.pagesTotal*60):100;
        $("progressBar").style.width=pct+"%";
        $("progressText").textContent="Checking Pages "+state.pagesChecked+" / "+state.pagesTotal;
        setStatus("Checking Pages: "+state.pagesChecked.toLocaleString()+" / "+state.pagesTotal.toLocaleString()+" repositories · "+state.liveResults.length.toLocaleString()+" Pages sites found…","busy");
      }
    };
    await Promise.all(Array.from({length:Math.min(4,candidates.length)},()=>worker()));
    if(stopped&&stopped.name==="AbortError")throw stopped;
    return stopped;
  }

  function cancelSearch(fullName){
    const site=state.liveResults.find(item=>item.full_name===fullName);
    if(!site||site.pagesCheckStatus==="checking")return;
    const pieces=String(fullName||"").split("/");
    if(pieces.length!==2){site.pagesCheckStatus="error";site.pagesCheckMessage="Invalid repository name.";renderLive();return}
    site.pagesCheckStatus="checking";
    site.pagesCheckMessage="";
    renderLive();
    setStatus("Checking GitHub Pages settings for "+fullName+"…","busy");
    try{
      const headers={Accept:"application/vnd.github+json"};
      if(state.token)headers.Authorization="Bearer "+state.token;
      const response=await fetch("https://api.github.com/repos/"+encodeURIComponent(pieces[0])+"/"+encodeURIComponent(pieces[1])+"/pages",{headers,cache:"no-store"});
      if(response.status===404){
        site.pagesCheckStatus="no_pages";
        site.pagesCheckMessage="GitHub did not return a Pages site for this repository.";
        renderLive();
        setStatus(fullName+" has no Pages site reported by GitHub. Open its repository to inspect it.","");
        return;
      }
      if(response.status===403||response.status===429){
        throw new Error("GitHub API rate limit or access restriction. Try again later, or save an optional GitHub token.");
      }
      if(!response.ok)throw new Error("GitHub Pages API returned HTTP "+response.status+".");
      const data=await response.json();
      const actualUrl=safeUrl(data.html_url);
      const deployment=String(data.status||"unknown").toLowerCase();
      site.pagesDeploymentStatus=deployment;
      if(!actualUrl){
        site.pagesCheckStatus="error";
        site.pagesCheckMessage="GitHub returned Pages settings without a valid site URL.";
        throw new Error(site.pagesCheckMessage);
      }
      if(data.public===false){
        site.pagesCheckStatus="not_ready";
        site.pagesCheckMessage="GitHub reports that this Pages site is access-restricted, not public.";
        renderLive();
        setStatus(fullName+" has a Pages site, but GitHub does not report it as publicly accessible.","");
        return;
      }
      if(deployment!=="built"){
        site.pagesCheckStatus="not_ready";
        site.pagesCheckMessage="GitHub Pages deployment is "+deployment+"; it is not marked as built yet.";
        renderLive();
        setStatus(fullName+" has a Pages site, but its deployment is "+deployment+".","busy");
        return;
      }
      site.verifiedPagesUrl=actualUrl;
      site.pagesCheckStatus="ready";
      site.pagesCheckMessage="GitHub reports a built Pages deployment. Open the verified URL.";
      renderLive();
      setStatus("Verified the GitHub Pages URL for "+fullName+".","ok");
    }catch(error){
      site.pagesCheckStatus="error";
      site.pagesCheckMessage=error.message||"Pages verification failed.";
      renderLive();
      setStatus("Could not verify Pages for "+fullName+": "+site.pagesCheckMessage,"error");
    }
  }
  function cancelSearch(){if(state.controller)state.controller.abort();state.runId++;state.busy=false;state.controller=null;$("cancelSearch").hidden=true;$("progressTrack").hidden=true;$("progressText").textContent="";setStatus("Search cancelled.","")}
  async function loadCatalogue(){try{let data;if(window.gpfDesktop&&typeof window.gpfDesktop.loadCatalogue==="function"){data=await window.gpfDesktop.loadCatalogue()}else{const response=await fetch("./data/sites.json");if(!response.ok)throw new Error("Could not load data/sites.json (HTTP "+response.status+").");data=await response.json()}state.metadata=data;state.catalogue=Array.isArray(data.sites)?data.sites:[];const langs=Array.from(new Set(state.catalogue.map(s=>s.language).filter(Boolean))).sort();$("languageSelect").innerHTML='<option value="">Any language</option>'+langs.map(l=>'<option value="'+escapeHtml(l)+'">'+escapeHtml(l)+'</option>').join("");updateStats();applyCatalogue();setStatus("Loaded "+state.catalogue.length.toLocaleString()+" catalogue records. Live search is available in the other tab.","ok")}catch(error){state.catalogue=[];updateStats();setStatus("Catalogue could not load: "+error.message+" Use Live GitHub search or reload the page.","error");$("resultsGrid").innerHTML="";$("emptyState").hidden=false}}
  function loadToken(){try{state.token=localStorage.getItem("gpf_github_token")||""}catch(_){state.token=""}$("tokenInput").value=state.token}
  function saveToken(){state.token=$("tokenInput").value.trim();try{if(state.token)localStorage.setItem("gpf_github_token",state.token);else localStorage.removeItem("gpf_github_token")}catch(_){setStatus("Browser storage is disabled. The token remains active only until this page closes.","")}setStatus(state.token?"Token saved in this browser only.":"No token saved. Public API limits apply.","ok")}
  
  $("searchForm").addEventListener("submit",event=>{event.preventDefault();if(state.mode==="live")liveSearch();else applyCatalogue()});
  document.querySelectorAll(".mode-tab").forEach(button=>button.addEventListener("click",()=>switchMode(button.dataset.mode)));
  $("categorySelect").addEventListener("change",applyCatalogue);$("languageSelect").addEventListener("change",applyCatalogue);
  $("sortSelect").addEventListener("change",()=>{if(state.mode==="live"){state.liveResults=sortSites(state.liveResults);state.page=1;renderLive()}else applyCatalogue()});
  $("quickFilters").addEventListener("click",event=>{const button=event.target.closest("[data-category]");if(!button)return;$("categorySelect").value=button.dataset.category;document.querySelectorAll(".quick-filter").forEach(item=>item.classList.toggle("active",item===button));applyCatalogue()});
  $("loadMore").addEventListener("click",()=>{state.page++;if(state.mode==="catalogue")renderCatalogue();else renderLive()});
  $("clearFilters").addEventListener("click",()=>{$("searchInput").value="";$("categorySelect").value="all";$("languageSelect").value="";document.querySelectorAll(".quick-filter").forEach(item=>item.classList.toggle("active",item.dataset.category==="all"));if(state.mode==="catalogue")applyCatalogue();else liveSearch()});
  $("cancelSearch").addEventListener("click",cancelSearch);$("saveToken").addEventListener("click",saveToken);
  $("clearToken").addEventListener("click",()=>{$("tokenInput").value="";state.token="";try{localStorage.removeItem("gpf_github_token")}catch(_){}setStatus("Saved token cleared.","ok")});
  $("searchInput").addEventListener("keydown",event=>{if(event.key==="Escape"){$("searchInput").value="";if(state.mode==="catalogue")applyCatalogue()}});
  document.addEventListener("keydown",event=>{if(event.key==="/"&&!/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)){event.preventDefault();$("searchInput").focus()}});
  loadToken();loadCatalogue();
})();