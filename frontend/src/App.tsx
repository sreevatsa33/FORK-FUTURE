import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Background, Controls, MiniMap, ReactFlow, type Edge, type Node } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { Activity, ArrowDownUp, ChevronDown, CircleDot, FileCode2, GitBranch, GitFork, Maximize2, Minimize2, Moon, Network, Plus, Search, Sun, Waypoints, X } from 'lucide-react'

type Analysis = {
  root: string
  head: string
  branch: string
  nodes: Array<{ id: string; label: string; language: string; lines: number; fan_in: number; fan_out: number; imports: string[] }>
  edges: Array<{ source: string; target: string; import_name: string }>
  metrics: { files: number; internal_dependencies: number; external_imports: number; weakly_connected_components: number; dependency_density: number; total_lines: number; languages: Record<string, number>; top_fan_out: Array<{ id: string; fan_out: number }> }
  truncated: boolean
}

type Scenario = { id: string; title: string; decision: string; base_commit: string; worktree: string; status: string; note: string }
type Comparison = { baseline: Analysis['metrics']; alternate: Analysis['metrics']; baseline_graph: { nodes: Analysis['nodes']; edges: Analysis['edges'] }; alternate_graph: { nodes: Analysis['nodes']; edges: Analysis['edges'] }; files_added: string[]; files_removed: string[]; dependencies_added: string[][]; dependencies_removed: string[][]; impact: { changed_files: string[]; likely_affected_tests: string[]; test_discovery: string }; interpretation: string }
type PatchPreview = { moved_from: string; moved_to: string; imports_updated: number; updated_files: string[]; warnings: string[]; patches: Array<{ path: string; change: string; diff: string }> }
type WhatIfPlan = { hypothesis: string; evidence: Array<{ path: string; matched_terms: string[]; fan_in: number; fan_out: number }>; affected_files: string[]; likely_affected_tests: string[]; proposed_transformation: { type: 'move_module'; source_path: string; destination_path: string } | null; analysis_scope: string; limitations: string[] }

const API = import.meta.env.VITE_API_URL || (import.meta.env.DEV ? 'http://localhost:8000' : '')

export default function App() {
  const [theme, setTheme] = useState<'dark' | 'light'>('dark')
  const [repoPath, setRepoPath] = useState(() => new URLSearchParams(window.location.search).get('repo_path') || '')
  const [analysis, setAnalysis] = useState<Analysis | null>(null)
  const [scenario, setScenario] = useState<Scenario | null>(null)
  const [comparison, setComparison] = useState<Comparison | null>(null)
  const [title, setTitle] = useState('What if we changed the database?')
  const [titleCustomized, setTitleCustomized] = useState(false)
  const [decision, setDecision] = useState('Explore replacing the current database with PostgreSQL. Identify affected modules, dependencies and migration considerations.')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('Connect a local Git repository to reconstruct its architecture.')
  const [importUrl, setImportUrl] = useState('')
  const [importRef, setImportRef] = useState('')
  const [scenarios, setScenarios] = useState<Scenario[]>([])
  const [sourcePath, setSourcePath] = useState('')
  const [destinationPath, setDestinationPath] = useState('')
  const [patchPreview, setPatchPreview] = useState<PatchPreview | null>(null)
  const [whatIfPlan, setWhatIfPlan] = useState<WhatIfPlan | null>(null)
  const [activeView, setActiveView] = useState<'lab' | 'timelines' | 'experiments'>('lab')
  const [graphFullscreen, setGraphFullscreen] = useState(false)
  const [timelineFullscreen, setTimelineFullscreen] = useState(false)
  const [graphSearch, setGraphSearch] = useState('')
  const [graphLanguage, setGraphLanguage] = useState('all')
  const [selectedNodeId, setSelectedNodeId] = useState('')
  const graphPanelRef = useRef<HTMLElement>(null)

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setGraphFullscreen(false)
        setTimelineFullscreen(false)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])

  const toggleGraphFullscreen = () => setGraphFullscreen(current => !current)

  const analyze = async () => {
    setBusy(true); setError(''); setComparison(null); setScenario(null)
    try {
      const response = await fetch(`${API}/api/analyze`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ repo_path: repoPath }) })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Analysis failed')
      setAnalysis(data); setNotice('Architecture reconstructed. You can now create an alternate timeline.')
      await loadScenarios(repoPath)
    } catch (e) { setError(e instanceof Error ? e.message : 'Unexpected error') }
    finally { setBusy(false) }
  }

  const importRepository = async () => {
    setBusy(true); setError('')
    try {
      const response = await fetch(`${API}/api/repositories/import`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url: importUrl, ref: importRef.trim() || null }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Repository import failed')
      setRepoPath(data.repository)
      setNotice(`Imported ${data.name}. Ready for local analysis.`)
    } catch (e) { setError(e instanceof Error ? e.message : 'Unexpected error') }
    finally { setBusy(false) }
  }

  const loadScenarios = async (path = repoPath) => {
    if (!path.trim()) return
    try {
      const response = await fetch(`${API}/api/scenarios?repo_path=${encodeURIComponent(path)}`)
      const data = await response.json()
      if (response.ok) setScenarios(data.scenarios || [])
    } catch {
      setScenarios([])
    }
  }

  const createScenario = async () => {
    setBusy(true); setError('')
    try {
      const response = await fetch(`${API}/api/scenarios`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ repo_path: repoPath, title, decision }) })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Scenario creation failed')
      setScenario(data); setComparison(null); setPatchPreview(null)
      setNotice('An isolated experimental worktree has been created. No code has been transformed yet.')
      await loadScenarios(repoPath)
    } catch (e) { setError(e instanceof Error ? e.message : 'Unexpected error') }
    finally { setBusy(false) }
  }

  const analyzeHypothesis = async () => {
    setBusy(true); setError(''); setWhatIfPlan(null)
    if (!titleCustomized) setTitle(decision.trim().slice(0, 100))
    try {
      const response = await fetch(`${API}/api/what-if`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ repo_path: repoPath, hypothesis: decision }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'What-if analysis failed')
      setWhatIfPlan(data)
      setSourcePath(data.proposed_transformation?.source_path || '')
      setDestinationPath(data.proposed_transformation?.destination_path || '')
      setPatchPreview(null)
      setNotice('Local static analysis complete. Findings show matched repository evidence, not predicted code changes.')
    } catch (e) { setError(e instanceof Error ? e.message : 'Unexpected error') }
    finally { setBusy(false) }
  }

  const compare = async () => {
    if (!scenario) return
    setBusy(true); setError('')
    try {
      const response = await fetch(`${API}/api/compare`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ repo_path: repoPath, scenario_id: scenario.id }) })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Comparison failed')
      setComparison(data); setNotice('Comparison generated from the current repository and scenario worktree. Differences are measured, not predicted.')
    } catch (e) { setError(e instanceof Error ? e.message : 'Unexpected error') }
    finally { setBusy(false) }
  }

  const openTimeline = async (item: Scenario) => {
    setScenario(item)
    setComparison(null)
    setBusy(true)
    setError('')
    try {
      const response = await fetch(`${API}/api/compare`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ repo_path: repoPath, scenario_id: item.id }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Comparison failed')
      setComparison(data)
      setNotice(`Timeline generated: ${item.title}`)
    } catch (e) { setError(e instanceof Error ? e.message : 'Unexpected error') }
    finally { setBusy(false) }
  }

  const previewMove = async () => {
    if (!scenario || !sourcePath.trim() || !destinationPath.trim()) return
    setBusy(true); setError('')
    try {
      const response = await fetch(`${API}/api/scenarios/${scenario.id}/transform/move/preview`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ repo_path: repoPath, source_path: sourcePath, destination_path: destinationPath }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Patch preview failed')
      setPatchPreview(data)
      setNotice('Patch preview generated. Apply only if the proposed move and import rewrites are correct.')
    } catch (e) { setError(e instanceof Error ? e.message : 'Unexpected error') }
    finally { setBusy(false) }
  }

  const applyMove = async () => {
    if (!scenario || !sourcePath.trim() || !destinationPath.trim()) return
    setBusy(true); setError('')
    try {
      const response = await fetch(`${API}/api/scenarios/${scenario.id}/transform/move`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ repo_path: repoPath, source_path: sourcePath, destination_path: destinationPath }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Transformation failed')
      setScenario(data.scenario)
      setPatchPreview(null)
      setNotice(`Transformation applied: ${data.result.moved_from} → ${data.result.moved_to}.`)
      await loadScenarios(repoPath)
    } catch (e) { setError(e instanceof Error ? e.message : 'Unexpected error') }
    finally { setBusy(false) }
  }

  const graphLanguages = useMemo(
    () => analysis ? Object.keys(analysis.metrics.languages).sort() : [],
    [analysis],
  )

  const filteredGraphNodes = useMemo(() => {
    if (!analysis) return []
    const search = graphSearch.trim().toLowerCase()
    return analysis.nodes
      .filter(node => graphLanguage === 'all' || node.language === graphLanguage)
      .filter(node => !search || node.id.toLowerCase().includes(search) || node.language.toLowerCase().includes(search))
      .slice(0, 500)
  }, [analysis, graphLanguage, graphSearch])

  const flow = useMemo(() => {
    if (!analysis) return { nodes: [] as Node[], edges: [] as Edge[] }
    const visibleIds = new Set(filteredGraphNodes.map(item => item.id))
    const maxPerRow = 5
    const nodes: Node[] = filteredGraphNodes.map((item, index) => ({
      id: item.id,
      position: { x: (index % maxPerRow) * 235, y: Math.floor(index / maxPerRow) * 125 },
      data: { label: <div className="node-content"><span className="node-language">{item.language}</span><strong>{item.label}</strong><small>{item.fan_out} outgoing · {item.lines} lines</small></div> },
      className: 'file-node',
    }))
    const edges: Edge[] = analysis.edges
      .filter(edge => visibleIds.has(edge.source) && visibleIds.has(edge.target))
      .map((edge, index) => ({ id: `e-${index}`, source: edge.source, target: edge.target, animated: false, style: { stroke: 'var(--edge)', strokeWidth: 1.5 } }))
    return { nodes, edges }
  }, [analysis, filteredGraphNodes])

  const selectedNode = analysis?.nodes.find(node => node.id === selectedNodeId)
  const selectedNodeDependencies = useMemo(
    () => selectedNode && analysis
      ? analysis.edges.filter(edge => edge.source === selectedNode.id || edge.target === selectedNode.id)
      : [],
    [analysis, selectedNode],
  )

  const timelineFlows = useMemo(() => {
    if (!comparison) return null

    const makeGraph = (
      graph: Comparison['baseline_graph'],
      kind: 'baseline' | 'alternate',
    ) => {
      const nodes: Node[] = graph.nodes.slice(0, 80).map((item, index) => {
        const added = kind === 'alternate' && comparison.files_added.includes(item.id)
        const removed = kind === 'baseline' && comparison.files_removed.includes(item.id)
        return {
          id: item.id,
          position: { x: (index % 5) * 210, y: Math.floor(index / 5) * 118 },
          data: { label: <div className="node-content"><span className="node-language">{item.language}</span><strong>{item.id}</strong><small>{item.fan_out} outgoing · {item.lines} lines</small></div> },
          className: `file-node ${added ? 'node-added' : removed ? 'node-removed' : ''}`,
        }
      })

      const addedEdges = new Set(comparison.dependencies_added.map(edge => `${edge[0]}→${edge[1]}`))
      const removedEdges = new Set(comparison.dependencies_removed.map(edge => `${edge[0]}→${edge[1]}`))
      const edges: Edge[] = graph.edges.map((edge, index) => {
        const key = `${edge.source}→${edge.target}`
        const highlighted = kind === 'alternate'
          ? addedEdges.has(key)
          : removedEdges.has(key)
        return {
          id: `${kind}-${index}`,
          source: edge.source,
          target: edge.target,
          animated: highlighted,
          style: highlighted
            ? { stroke: kind === 'alternate' ? '#62d7c5' : '#e77c92', strokeWidth: 3 }
            : { stroke: 'var(--edge)', strokeWidth: 1.5 },
        }
      })

      return { nodes, edges }
    }

    return {
      baseline: makeGraph(comparison.baseline_graph, 'baseline'),
      alternate: makeGraph(comparison.alternate_graph, 'alternate'),
    }
  }, [comparison])

  const exportReport = useCallback(() => {
    if (!analysis) return
    const report = { product: 'FORK//FUTURE', version: '2.0.0', generated_at: new Date().toISOString(), analysis, scenario, comparison }
    const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' }))
    const anchor = document.createElement('a'); anchor.href = url; anchor.download = 'fork-future-report.json'; anchor.click(); URL.revokeObjectURL(url)
  }, [analysis, scenario, comparison])

  return <main className={`app ${theme}`}>
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark"><GitFork size={21} /></div><div><strong>FORK<span>//</span>FUTURE</strong><small>COUNTERFACTUAL ENGINEERING</small></div></div>
      <div className="side-label">WORKSPACE</div>
      <button type="button" className={`side-item ${activeView === 'lab' ? 'active' : ''}`} aria-current={activeView === 'lab' ? 'page' : undefined} onClick={() => setActiveView('lab')}><Network size={17} /> Architecture lab</button>
      <button type="button" className={`side-item ${activeView === 'timelines' ? 'active' : ''}`} aria-current={activeView === 'timelines' ? 'page' : undefined} onClick={() => { setActiveView('timelines'); if (repoPath) void loadScenarios(repoPath) }}><GitBranch size={17} /> Timelines <span className="soon">{scenarios.length}</span></button>
      <button type="button" className={`side-item ${activeView === 'experiments' ? 'active' : ''}`} aria-current={activeView === 'experiments' ? 'page' : undefined} onClick={() => { setActiveView('experiments'); if (repoPath) void loadScenarios(repoPath) }}><Activity size={17} /> Experiments <span className="soon">{scenarios.length}</span></button>
      <div className="sidebar-bottom"><div className="engine-status"><span /> LOCAL ENGINE <b>READY</b></div><small>FORK//FUTURE v2.0.0</small></div>
    </aside>
    <section className="main-area">
      <header className="topbar"><div><span className="breadcrumb">WORKSPACE /</span> {activeView === 'lab' ? 'ARCHITECTURE LAB' : activeView === 'timelines' ? 'TIMELINES' : 'EXPERIMENTS'}</div><div className="top-actions"><span className="local-pill">● LOCAL MODE</span><button className="icon-button" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')} aria-label="Toggle theme">{theme === 'dark' ? <Sun size={17} /> : <Moon size={17} />}</button></div></header>
      <div className="content">
        {activeView === 'lab' && <>
        <section className="hero"><div><div className="eyebrow"><span /> EXPLORE ALTERNATE HISTORIES</div><h1>What if your codebase<br /><em>had taken another path?</em></h1><p>Reconstruct architecture. Explore decisions. Compare the futures your code could have taken.</p></div><div className="hero-symbol"><Waypoints size={76} strokeWidth={1} /></div></section>
        <section className="connect-panel panel">
          <div className="section-heading"><div><span className="step">01</span><div><h2>Connect a repository</h2><p>Use a local Git checkout or import a public GitHub repository.</p></div></div><span className="micro-tag">LOCAL ENGINE</span></div>
          <div className="connect-row"><input aria-label="Local repository path" value={repoPath} onChange={e => setRepoPath(e.target.value)} placeholder="/Users/you/projects/my-repository" /><button className="primary-button" disabled={busy || !repoPath.trim()} onClick={analyze}>{busy ? 'Working…' : 'Analyze repository'} <ArrowDownUp size={15} /></button></div>
          <div className="import-row"><input aria-label="GitHub repository URL" value={importUrl} onChange={e => setImportUrl(e.target.value)} placeholder="https://github.com/owner/repository" /><input aria-label="GitHub branch or tag" value={importRef} onChange={e => setImportRef(e.target.value)} placeholder="branch or tag (optional)" /><button className="secondary-button" disabled={busy || !importUrl.trim()} onClick={importRepository}>Import GitHub</button></div>
          {analysis && <div className="repo-meta"><span><GitBranch size={13} /> {analysis.branch}</span><span>HEAD {analysis.head.slice(0, 9)}</span><span>{analysis.root}</span></div>}
        </section>
        {error && <div className="error-banner" role="alert">{error}</div>}
        <div className="notice" role="status"><span className="notice-dot" />{notice}</div>
        {analysis && <>
          <section className="metrics-grid">
            <Metric label="SOURCE FILES" value={analysis.metrics.files.toLocaleString()} hint="Discovered files" />
            <Metric label="DEPENDENCIES" value={analysis.metrics.internal_dependencies.toLocaleString()} hint="Internal relationships" />
            <Metric label="TOTAL LINES" value={analysis.metrics.total_lines.toLocaleString()} hint="Across analyzed files" />
            <Metric label="COMPONENTS" value={analysis.metrics.weakly_connected_components.toLocaleString()} hint="Weakly connected groups" />
          </section>
          {analysis.truncated && <div className="warning-banner">Analysis reached the configured file limit. Increase FORK_FUTURE_MAX_FILES to inspect larger repositories.</div>}
          <section ref={graphPanelRef} className={`panel graph-panel ${graphFullscreen ? 'graph-fullscreen' : ''}`}>
            <div className="panel-title">
              <div><span className="step">02</span><div><h2>Architecture map</h2><p>Explore source files and their resolved internal dependencies.</p></div></div>
              <div className="graph-actions"><span className="micro-tag">{analysis.nodes.length.toLocaleString()} FILES · {analysis.edges.length.toLocaleString()} EDGES</span><button type="button" className="icon-button" onClick={toggleGraphFullscreen} aria-label={graphFullscreen ? 'Exit graph fullscreen' : 'Open graph fullscreen'}>{graphFullscreen ? <Minimize2 size={16} /> : <Maximize2 size={16} />}</button></div>
            </div>
            <div className="graph-toolbar">
              <label className="graph-search"><Search size={16} /><input value={graphSearch} onChange={event => { setGraphSearch(event.target.value); setSelectedNodeId('') }} placeholder="Find a file or language…" aria-label="Search architecture files" />{graphSearch && <button type="button" onClick={() => setGraphSearch('')} aria-label="Clear search"><X size={14} /></button>}</label>
              <label className="language-filter"><span>LANGUAGE</span><select value={graphLanguage} onChange={event => { setGraphLanguage(event.target.value); setSelectedNodeId('') }} aria-label="Filter by language"><option value="all">All languages</option>{graphLanguages.map(language => <option key={language} value={language}>{language}</option>)}</select><ChevronDown size={14} /></label>
              <span className="graph-result-count">Showing <strong>{filteredGraphNodes.length.toLocaleString()}</strong> of {analysis.nodes.length.toLocaleString()}</span>
            </div>
            {analysis.nodes.length > 500 && filteredGraphNodes.length === 500 && <div className="graph-limit-note">Showing the first 500 matching files. Search or filter by language to narrow the map.</div>}
            <div className="graph-layout">
              <div className="graph-canvas">
                {flow.nodes.length > 0 && <ReactFlow nodes={flow.nodes} edges={flow.edges} fitView minZoom={0.1} maxZoom={1.8} onNodeClick={(_, node) => setSelectedNodeId(node.id)}>
                  <Background color="var(--grid)" gap={22} /><Controls /><MiniMap nodeColor="var(--minimap-node)" maskColor="var(--minimap-mask)" />
                </ReactFlow>}
                {analysis.nodes.length === 0 && <div className="empty-graph">No supported source files found.</div>}
                {analysis.nodes.length > 0 && filteredGraphNodes.length === 0 && <div className="empty-graph"><Search size={20} /><strong>No matching files</strong><span>Try a different search or language.</span></div>}
              </div>
              {selectedNode ? <aside className="node-inspector">
                <div className="inspector-heading"><span>FILE INSPECTOR</span><button type="button" className="icon-button" onClick={() => setSelectedNodeId('')} aria-label="Close file inspector"><X size={15} /></button></div>
                <span className="inspector-language"><FileCode2 size={14} />{selectedNode.language}</span>
                <strong className="inspector-path">{selectedNode.id}</strong>
                <div className="inspector-metrics"><span><b>{selectedNode.fan_in}</b> importers</span><span><b>{selectedNode.fan_out}</b> imports</span><span><b>{selectedNode.lines}</b> lines</span></div>
                <div className="inspector-relations"><span>CONNECTED FILES</span>{selectedNodeDependencies.length ? selectedNodeDependencies.slice(0, 8).map(edge => {
                  const relatedPath = edge.source === selectedNode.id ? edge.target : edge.source
                  return <button type="button" key={`${edge.source}-${edge.target}`} onClick={() => { setGraphSearch(relatedPath); setSelectedNodeId(relatedPath) }}><CircleDot size={13} /><code>{relatedPath}</code></button>
                }) : <small>No resolved internal relationships.</small>}</div>
              </aside> : <aside className="graph-guide"><Waypoints size={20} /><strong>Inspect the architecture</strong><span>Select any file node to see its connections and size.</span></aside>}
            </div>
            <div className="graph-foot"><span>Connections are inferred from local source code; verify before acting.</span><span>Drag to pan · Scroll to zoom · Esc to exit fullscreen</span></div>
          </section>
          <section className="scenario-grid"><div className="panel scenario-panel"><div className="panel-title"><div><span className="step">03</span><div><h2>Explore a what-if</h2><p>Map a hypothesis to local repository evidence before changing anything.</p></div></div><Plus size={18} /></div><label>SCENARIO TITLE</label><input aria-label="Scenario title" value={title} onChange={e => { setTitle(e.target.value); setTitleCustomized(true) }} /><label>WHAT-IF HYPOTHESIS</label><textarea aria-label="What-if hypothesis" value={decision} onChange={e => { setDecision(e.target.value); setWhatIfPlan(null); setSourcePath(''); setDestinationPath(''); setPatchPreview(null) }} rows={4} /><button type="button" className="secondary-button full" disabled={busy || !repoPath.trim() || decision.trim().length < 10} onClick={analyzeHypothesis}>{busy ? 'Analyzing locally…' : 'Analyze hypothesis'} <Network size={15} /></button>
            {whatIfPlan && <div className="whatif-plan">
              <div className="plan-header"><strong>Local evidence map</strong><span>{whatIfPlan.evidence.length} matched files · {whatIfPlan.affected_files.length} impacted</span></div>
              <p>{whatIfPlan.analysis_scope}</p>
              {whatIfPlan.evidence.length ? <div className="evidence-list">{whatIfPlan.evidence.slice(0, 8).map(item => <div key={item.path}><code>{item.path}</code><span>matched: {item.matched_terms.join(', ')} · {item.fan_in} importers</span></div>)}</div> : <div className="no-evidence">No source paths or import names matched the hypothesis. Try naming a module, library, or exact file.</div>}
              <div className="plan-tests"><strong>Likely affected files</strong><span>{whatIfPlan.affected_files.length ? whatIfPlan.affected_files.join(', ') : 'No dependent files found'}</span></div>
              <div className="plan-tests"><strong>Potentially affected tests</strong><span>{whatIfPlan.likely_affected_tests.length ? whatIfPlan.likely_affected_tests.join(', ') : 'No connected test/spec paths found'}</span></div>
              {whatIfPlan.proposed_transformation ? <div className="supported-plan">Supported action detected: move <code>{whatIfPlan.proposed_transformation.source_path}</code> to <code>{whatIfPlan.proposed_transformation.destination_path}</code>. Create a scenario to preview the real patch.</div> : <div className="unsupported-plan">No safe code edit was inferred. For a real graph change, describe an explicit move, e.g. “Move src/auth.py to src/services/auth.py”.</div>}
              {whatIfPlan.limitations.map(item => <small className="field-note" key={item}>{item}</small>)}
            </div>}
            <button className="primary-button full" disabled={busy || !title.trim() || decision.trim().length < 10} onClick={createScenario}>Create isolated timeline <GitFork size={15} /></button><small className="field-note">Scenarios start as unchanged worktrees. Only reviewed, supported transformations change their graph.</small></div>
            <div className="panel compare-panel"><div className="panel-title"><div><span className="step">04</span><div><h2>Compare futures</h2><p>Inspect structural differences between realities.</p></div></div></div>{scenario ? <><div className="scenario-card"><span className="scenario-status">EXPERIMENT CREATED</span><strong>{scenario.title}</strong><small>{scenario.id} · {scenario.base_commit.slice(0, 9)}</small><p>{scenario.note}</p></div><button className="secondary-button full" disabled={busy} onClick={compare}>Compare architectures <ArrowDownUp size={15} /></button></> : <div className="locked-state"><GitFork size={28} /><strong>No alternate timeline yet</strong><span>Create a scenario to enable comparison.</span></div>}</div></section>
          {scenario && <section className="panel transform-panel">
            <div className="panel-title"><div><span className="step">04</span><div><h2>Controlled transformation</h2><p>Preview a module move before changing the scenario worktree.</p></div></div></div>
            <div className="transform-row">
              <input value={sourcePath} onChange={e => setSourcePath(e.target.value)} placeholder="src/old/module.ts" />
              <ArrowDownUp size={14} />
              <input value={destinationPath} onChange={e => setDestinationPath(e.target.value)} placeholder="src/new/module.ts" />
              <button className="secondary-button" disabled={busy || !sourcePath.trim() || !destinationPath.trim()} onClick={previewMove}>Preview patch</button>
            </div>
            {patchPreview && <div className="patch-preview">
              <div className="patch-summary"><strong>{patchPreview.moved_from} → {patchPreview.moved_to}</strong><span>{patchPreview.imports_updated} file(s) updated</span></div>
              {patchPreview.warnings.map(warning => <div className="warning-banner" key={warning}>{warning}</div>)}
              {patchPreview.patches.map(patch => <details key={patch.path}><summary>{patch.change}: {patch.path}</summary><pre>{patch.diff || 'No textual diff'}</pre></details>)}
              <button className="primary-button" disabled={busy} onClick={applyMove}>Apply transformation</button>
            </div>}
          </section>}
          {scenarios.length > 0 && <section className="panel history-panel"><div className="panel-title"><div><span className="step">05</span><div><h2>Timeline history</h2><p>Previously created alternate futures for this repository.</p></div></div></div><div className="history-list">{scenarios.map(item => <button key={item.id} className={scenario?.id === item.id ? 'history-item active' : 'history-item'} onClick={() => setScenario(item)}><span>{item.status}</span><strong>{item.title}</strong><small>{item.id} · {item.base_commit.slice(0, 9)}</small></button>)}</div></section>}
          {comparison && <section className="panel results-panel"><div className="panel-title"><div><span className="step">06</span><div><h2>Counterfactual report</h2><p>{comparison.interpretation}</p></div></div><button className="secondary-button" onClick={exportReport}>Export JSON</button></div><div className="comparison-table"><div></div><strong>BASELINE</strong><strong>ALTERNATE</strong>{(['files', 'internal_dependencies', 'external_imports', 'total_lines', 'weakly_connected_components'] as const).map(key => <div className="comparison-row" key={key}><span>{key.replace(/_/g, ' ')}</span><b>{comparison.baseline[key]}</b><b>{comparison.alternate[key]}</b></div>)}</div><div className="diff-columns"><div><strong>Files added</strong><span>{comparison.files_added.length}</span>{comparison.files_added.map(item => <code key={item}>{item}</code>)}</div><div><strong>Files removed</strong><span>{comparison.files_removed.length}</span>{comparison.files_removed.map(item => <code key={item}>{item}</code>)}</div></div><div className="impact-panel"><strong>Impact and test discovery</strong><span>{comparison.impact.test_discovery}</span><div className="diff-columns"><div><strong>Changed files</strong>{comparison.impact.changed_files.map(item => <code key={item}>{item}</code>)}</div><div><strong>Likely affected tests</strong>{comparison.impact.likely_affected_tests.length ? comparison.impact.likely_affected_tests.map(item => <code key={item}>{item}</code>) : <span>No test/spec paths detected</span>}</div></div></div></section>}
        </>}
        </>}
        {activeView === 'timelines' && <section className="workspace-view panel">
          <div className="panel-title"><div><span className="step">T</span><div><h2>Timeline history</h2><p>Every alternate future created for the connected repository.</p></div></div><button type="button" className="secondary-button" onClick={() => setActiveView('lab')}>Open architecture lab</button></div>
          {scenarios.length === 0 ? <div className="empty-view"><GitBranch size={30} /><strong>No timelines yet</strong><span>Create an isolated scenario in the architecture lab.</span></div> : <div className="timeline-list">{scenarios.map(item => <button type="button" key={item.id} className={`timeline-card ${scenario?.id === item.id ? 'active' : ''}`} onClick={() => void openTimeline(item)}><span className="timeline-status">{item.status}</span><strong>{item.title}</strong><p>{item.decision}</p><small>{item.base_commit.slice(0, 12)} · {item.id}</small></button>)}</div>}
          {scenario && <div className="timeline-detail"><div><span>SELECTED TIMELINE</span><strong>{scenario.title}</strong><p>{scenario.decision}</p></div><button type="button" className="primary-button" disabled={busy} onClick={compare}>Compare with baseline <ArrowDownUp size={15} /></button></div>}
          {comparison && timelineFlows && <section className={`timeline-graph-view ${timelineFullscreen ? 'timeline-fullscreen' : ''}`}>
            <div className="timeline-graph-heading"><div><span className="eyebrow">MEASURED SCENARIO DIFF</span><h3>{scenario?.title || 'Alternate timeline'}</h3></div><div className="timeline-heading-actions"><div className="diff-legend"><span><i className="legend-added" /> Added</span><span><i className="legend-removed" /> Removed</span></div><button type="button" className="icon-button" onClick={() => setTimelineFullscreen(value => !value)} aria-label={timelineFullscreen ? 'Exit scenario comparison fullscreen' : 'Open scenario comparison fullscreen'}>{timelineFullscreen ? <Minimize2 size={16} /> : <Maximize2 size={16} />}</button></div></div>
            <div className="timeline-graphs">
              <div className="timeline-graph panel"><div className="timeline-graph-label"><span>ORIGINAL TIMELINE</span><strong>{comparison.baseline.files} files · {comparison.baseline.internal_dependencies} dependencies</strong></div><div className="mini-graph"><ReactFlow nodes={timelineFlows.baseline.nodes} edges={timelineFlows.baseline.edges} fitView minZoom={0.1} maxZoom={1.5}><Background color="var(--grid)" gap={18} /><Controls /><MiniMap nodeColor="var(--minimap-node)" maskColor="rgba(5,8,12,.55)" bgColor="var(--panel)" /></ReactFlow></div></div>
              <div className="timeline-branch" aria-hidden="true"><GitBranch size={20} /><span>{comparison.files_added.length + comparison.files_removed.length} file shifts</span></div>
              <div className="timeline-graph panel"><div className="timeline-graph-label alternate"><span>AFTER APPLIED CHANGES</span><strong>{comparison.alternate.files} files · {comparison.alternate.internal_dependencies} dependencies</strong></div><div className="mini-graph"><ReactFlow nodes={timelineFlows.alternate.nodes} edges={timelineFlows.alternate.edges} fitView minZoom={0.1} maxZoom={1.5}><Background color="var(--grid)" gap={18} /><Controls /><MiniMap nodeColor="var(--minimap-node)" maskColor="rgba(5,8,12,.55)" bgColor="var(--panel)" /></ReactFlow></div></div>
            </div>
          </section>}
        </section>}
        {activeView === 'experiments' && <section className="workspace-view panel">
          <div className="panel-title"><div><span className="step">E</span><div><h2>Experiments</h2><p>Apply transformations and inspect counterfactual results.</p></div></div><button type="button" className="secondary-button" onClick={() => setActiveView('lab')}>Open architecture lab</button></div>
          {scenarios.length === 0 ? <div className="empty-view"><Activity size={30} /><strong>No experiments yet</strong><span>Create a scenario before running a controlled transformation.</span></div> : <><div className="experiment-grid">{scenarios.map(item => <button type="button" key={item.id} className={`experiment-card ${scenario?.id === item.id ? 'active' : ''}`} onClick={() => setScenario(item)}><span>{item.status}</span><strong>{item.title}</strong><small>{item.id}</small></button>)}</div>{scenario && <div className="experiment-detail"><div><span>ACTIVE EXPERIMENT</span><strong>{scenario.title}</strong><p>{scenario.note}</p></div><div className="transform-actions"><button type="button" className="secondary-button" onClick={() => setActiveView('lab')}>Configure transformation</button><button type="button" className="primary-button" disabled={busy} onClick={compare}>Run comparison</button></div></div>}</>}
        </section>}
        <footer><span>FORK//FUTURE <b>2.0.0</b></span><span>THE FUTURE IS A BRANCH.</span><span>LOCAL-FIRST · OPEN SOURCE</span></footer>
      </div>
    </section>
  </main>
}

function Metric({ label, value, hint }: { label: string; value: string; hint: string }) {
  return <div className="metric panel"><span>{label}</span><strong>{value}</strong><small>{hint}</small></div>
}
