import { useCallback, useMemo, useState } from 'react'
import { Background, Controls, MiniMap, ReactFlow, type Edge, type Node } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { Activity, ArrowDownUp, GitBranch, GitFork, Moon, Network, Plus, Sun, Waypoints } from 'lucide-react'

type Analysis = {
  root: string
  head: string
  branch: string
  nodes: Array<{ id: string; label: string; language: string; lines: number; fan_in: number; fan_out: number }>
  edges: Array<{ source: string; target: string; import_name: string }>
  metrics: { files: number; internal_dependencies: number; external_imports: number; weakly_connected_components: number; dependency_density: number; total_lines: number; languages: Record<string, number>; top_fan_out: Array<{ id: string; fan_out: number }> }
  truncated: boolean
}

type Scenario = { id: string; title: string; decision: string; base_commit: string; worktree: string; status: string; note: string }
type Comparison = { baseline: Analysis['metrics']; alternate: Analysis['metrics']; files_added: string[]; files_removed: string[]; dependencies_added: string[][]; dependencies_removed: string[][]; interpretation: string }

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'

export default function App() {
  const [theme, setTheme] = useState<'dark' | 'light'>('dark')
  const [repoPath, setRepoPath] = useState('')
  const [analysis, setAnalysis] = useState<Analysis | null>(null)
  const [scenario, setScenario] = useState<Scenario | null>(null)
  const [comparison, setComparison] = useState<Comparison | null>(null)
  const [title, setTitle] = useState('What if we changed the database?')
  const [decision, setDecision] = useState('Explore replacing the current database with PostgreSQL. Identify affected modules, dependencies and migration considerations.')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('Connect a local Git repository to reconstruct its architecture.')

  const analyze = async () => {
    setBusy(true); setError(''); setComparison(null); setScenario(null)
    try {
      const response = await fetch(`${API}/api/analyze`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ repo_path: repoPath }) })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Analysis failed')
      setAnalysis(data); setNotice('Architecture reconstructed. You can now create an alternate timeline.')
    } catch (e) { setError(e instanceof Error ? e.message : 'Unexpected error') }
    finally { setBusy(false) }
  }

  const createScenario = async () => {
    setBusy(true); setError('')
    try {
      const response = await fetch(`${API}/api/scenarios`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ repo_path: repoPath, title, decision }) })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Scenario creation failed')
      setScenario(data); setComparison(null); setNotice('An isolated experimental worktree has been created. No code has been transformed yet.')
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
      setComparison(data); setNotice('Comparison generated. This initial scenario is an unchanged baseline copy.')
    } catch (e) { setError(e instanceof Error ? e.message : 'Unexpected error') }
    finally { setBusy(false) }
  }

  const flow = useMemo(() => {
    if (!analysis) return { nodes: [] as Node[], edges: [] as Edge[] }
    const maxPerRow = 5
    const nodes: Node[] = analysis.nodes.map((item, index) => ({
      id: item.id,
      position: { x: (index % maxPerRow) * 235, y: Math.floor(index / maxPerRow) * 125 },
      data: { label: <div className="node-content"><span className="node-language">{item.language}</span><strong>{item.label}</strong><small>{item.fan_out} outgoing · {item.lines} lines</small></div> },
      className: 'file-node',
    }))
    const edges: Edge[] = analysis.edges.map((edge, index) => ({ id: `e-${index}`, source: edge.source, target: edge.target, animated: false, style: { stroke: 'var(--edge)', strokeWidth: 1.5 } }))
    return { nodes, edges }
  }, [analysis])

  const exportReport = useCallback(() => {
    if (!analysis) return
    const report = { product: 'FORK//FUTURE', version: '0.1.0', generated_at: new Date().toISOString(), analysis, scenario, comparison }
    const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' }))
    const anchor = document.createElement('a'); anchor.href = url; anchor.download = 'fork-future-report.json'; anchor.click(); URL.revokeObjectURL(url)
  }, [analysis, scenario, comparison])

  return <main className={`app ${theme}`}>
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark"><GitFork size={21} /></div><div><strong>FORK<span>//</span>FUTURE</strong><small>COUNTERFACTUAL ENGINEERING</small></div></div>
      <div className="side-label">WORKSPACE</div>
      <div className="side-item active"><Network size={17} /> Architecture lab</div>
      <div className="side-item"><GitBranch size={17} /> Timelines <span className="soon">0.2</span></div>
      <div className="side-item"><Activity size={17} /> Experiments <span className="soon">0.2</span></div>
      <div className="sidebar-bottom"><div className="engine-status"><span /> LOCAL ENGINE <b>READY</b></div><small>FORK//FUTURE v0.1.0</small></div>
    </aside>
    <section className="main-area">
      <header className="topbar"><div><span className="breadcrumb">WORKSPACE /</span> ARCHITECTURE LAB</div><div className="top-actions"><span className="local-pill">● LOCAL MODE</span><button className="icon-button" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')} aria-label="Toggle theme">{theme === 'dark' ? <Sun size={17} /> : <Moon size={17} />}</button></div></header>
      <div className="content">
        <section className="hero"><div><div className="eyebrow"><span /> EXPLORE ALTERNATE HISTORIES</div><h1>What if your codebase<br /><em>had taken another path?</em></h1><p>Reconstruct architecture. Explore decisions. Compare the futures your code could have taken.</p></div><div className="hero-symbol"><Waypoints size={76} strokeWidth={1} /></div></section>
        <section className="connect-panel panel"><div className="section-heading"><div><span className="step">01</span><div><h2>Connect a repository</h2><p>Point the local engine at a Git repository on your machine.</p></div></div><span className="micro-tag">LOCAL REPOSITORY</span></div><div className="connect-row"><input value={repoPath} onChange={e => setRepoPath(e.target.value)} placeholder="/Users/you/projects/my-repository" /><button className="primary-button" disabled={busy || !repoPath.trim()} onClick={analyze}>{busy ? 'Working…' : 'Analyze repository'} <ArrowDownUp size={15} /></button></div>{analysis && <div className="repo-meta"><span><GitBranch size={13} /> {analysis.branch}</span><span>HEAD {analysis.head.slice(0, 9)}</span><span>{analysis.root}</span></div>}</section>
        {error && <div className="error-banner">{error}</div>}
        <div className="notice"><span className="notice-dot" />{notice}</div>
        {analysis && <>
          <section className="metrics-grid">
            <Metric label="SOURCE FILES" value={analysis.metrics.files.toLocaleString()} hint="Discovered files" />
            <Metric label="DEPENDENCIES" value={analysis.metrics.internal_dependencies.toLocaleString()} hint="Internal relationships" />
            <Metric label="TOTAL LINES" value={analysis.metrics.total_lines.toLocaleString()} hint="Across analyzed files" />
            <Metric label="COMPONENTS" value={analysis.metrics.weakly_connected_components.toLocaleString()} hint="Weakly connected groups" />
          </section>
          {analysis.truncated && <div className="warning-banner">Analysis reached the configured file limit. Increase FORK_FUTURE_MAX_FILES to inspect larger repositories.</div>}
          <section className="panel graph-panel"><div className="panel-title"><div><span className="step">02</span><div><h2>Architecture map</h2><p>Detected source files and resolved internal dependencies.</p></div></div><span className="micro-tag">{analysis.nodes.length} NODES · {analysis.edges.length} EDGES</span></div><div className="graph-canvas"><ReactFlow nodes={flow.nodes} edges={flow.edges} fitView minZoom={0.1} maxZoom={1.8} proOptions={{ hideAttribution: true }}><Background color="var(--grid)" gap={22} /><Controls /><MiniMap nodeColor="var(--minimap-node)" maskColor="var(--minimap-mask)" /></ReactFlow>{analysis.nodes.length === 0 && <div className="empty-graph">No supported source files found.</div>}</div><div className="graph-foot"><span>Dependency resolution is best-effort in v0.1</span><span>Drag · Zoom · Explore</span></div></section>
          <section className="scenario-grid"><div className="panel scenario-panel"><div className="panel-title"><div><span className="step">03</span><div><h2>Create an alternate future</h2><p>Describe an architectural decision to investigate.</p></div></div><Plus size={18} /></div><label>SCENARIO TITLE</label><input value={title} onChange={e => setTitle(e.target.value)} /><label>ARCHITECTURAL HYPOTHESIS</label><textarea value={decision} onChange={e => setDecision(e.target.value)} rows={4} /><button className="primary-button full" disabled={busy || !title.trim() || decision.trim().length < 10} onClick={createScenario}>Create isolated timeline <GitFork size={15} /></button><small className="field-note">Creates a detached Git worktree at the current HEAD. It does not modify your original repository.</small></div>
            <div className="panel compare-panel"><div className="panel-title"><div><span className="step">04</span><div><h2>Compare futures</h2><p>Inspect structural differences between realities.</p></div></div></div>{scenario ? <><div className="scenario-card"><span className="scenario-status">EXPERIMENT CREATED</span><strong>{scenario.title}</strong><small>{scenario.id} · {scenario.base_commit.slice(0, 9)}</small><p>{scenario.note}</p></div><button className="secondary-button full" disabled={busy} onClick={compare}>Compare architectures <ArrowDownUp size={15} /></button></> : <div className="locked-state"><GitFork size={28} /><strong>No alternate timeline yet</strong><span>Create a scenario to enable comparison.</span></div>}</div></section>
          {comparison && <section className="panel results-panel"><div className="panel-title"><div><span className="step">05</span><div><h2>Counterfactual report</h2><p>{comparison.interpretation}</p></div></div><button className="secondary-button" onClick={exportReport}>Export JSON</button></div><div className="comparison-table"><div></div><strong>BASELINE</strong><strong>ALTERNATE</strong>{(['files', 'internal_dependencies', 'external_imports', 'total_lines', 'weakly_connected_components'] as const).map(key => <div className="comparison-row" key={key}><span>{key.replaceAll('_', ' ')}</span><b>{comparison.baseline[key]}</b><b>{comparison.alternate[key]}</b></div>)}</div><div className="diff-columns"><div><strong>Files added</strong><span>{comparison.files_added.length}</span>{comparison.files_added.map(item => <code key={item}>{item}</code>)}</div><div><strong>Files removed</strong><span>{comparison.files_removed.length}</span>{comparison.files_removed.map(item => <code key={item}>{item}</code>)}</div></div></section>}
        </>}
        <footer><span>FORK//FUTURE <b>0.1.0</b></span><span>THE FUTURE IS A BRANCH.</span><span>LOCAL-FIRST · OPEN SOURCE</span></footer>
      </div>
    </section>
  </main>
}

function Metric({ label, value, hint }: { label: string; value: string; hint: string }) {
  return <div className="metric panel"><span>{label}</span><strong>{value}</strong><small>{hint}</small></div>
}
