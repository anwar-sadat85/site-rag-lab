using './main.bicep'

param prefix = 'srl'
param environmentName = 'dev'
param location = 'australiaeast'

// Department of Conservation (CC BY 4.0). The sitemap is large, so crawlInclude limits it to the Great Walks tracks.
param sitemapUrl = 'https://www.doc.govt.nz/sitemap.xml'
param crawlInclude = '/tracks/(milford-track|routeburn-track|kepler-track|heaphy-track|abel-tasman-coast-track|lake-waikaremoana-great-walk|whanganui-journey|tongariro-northern-circuit|rakiura-track|paparoa-track|hump-ridge-track)/'

// '/other-pages/' itself is a copy of the main track page. Pages *below* it are real content
// (Heaphy's tide tables and history), hence the '$'.
param crawlExclude = '/(search-results|videos)/|/other-pages/$'
param crawlConcurrency = 4

// DOC logo/header text and page controls that the extractor keeps
param crawlStripLines = '^(Department of Conservation \\| Te Papa Atawhai|https://www\\.doc\\.govt\\.nz/?|Press and hold on map to activate|\\[Book online\\]\\(.*\\)|\\[View saved \\(\\d+\\)\\]\\(.*\\))$'

// Sections repeated on every main track page: campaign footer, generic safety list, feedback link
param crawlDropSections = '^(Nature.s in trouble|Stay safe in the outdoors|Give feedback|Page-level feedback)$'

// Track alerts (closures, washouts) are fetched after the page opens; don't store a page without them
param crawlWaitElement = '<doc-alerts'
param crawlWaitResponse = '/api/alerts/'

// Optional: your Entra object ID (az ad signed-in-user show --query id -o tsv)
// so you can browse the generated Markdown in the portal.
param adminPrincipalId = '8d9be3b7-4cf7-499e-aeef-83f49c96b65a'

// containerImage is set by scripts/deploy.sh; leave the default placeholder here.
