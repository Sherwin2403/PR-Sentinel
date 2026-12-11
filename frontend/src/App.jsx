
import { useState } from 'react'
import {
  LayoutDashboard,
  GitPullRequest,
  History,
  Settings,
  ShieldCheck,
  Search,
  Bell,
  ArrowUpRight,
  ArrowRight,
  Plus,
  FileCode2,
  AlertTriangle,
  CheckCircle2,
  Clock3,
  Activity,
  ChevronRight,
} from 'lucide-react'

import AnalyzePR from './AnalyzePR'
import AnalysisResults from './AnalysisResults'
import HistoryPage from './HistoryPage'
import { apiRequest } from './api'

const samplePRs = [
  {
    id: '#101',
    title: 'Authentication Update',
    repo: 'sample-ecommerce',
    author: 'Alex Morgan',
    risk: 'High',
    icon: ShieldCheck,
  },
  {
    id: '#102',
    title: 'Payment Calculation Refactor',
    repo: 'sample-ecommerce',
    author: 'Sarah Chen',
    risk: 'Medium',
    icon: FileCode2,
  },
  {
    id: '#103',
    title: 'Documentation Update',
    repo: 'sample-api',
    author: 'James Wilson',
    risk: 'Low',
    icon: CheckCircle2,
  },
]

function toOwnerRepo(value) {
  const text = value.trim().replace(/\.git$/, '').replace(/\/+$/, '')
  const match = text.match(/github\.com[/:]([^/\s]+\/[^/\s]+)/i)
  return match ? match[1] : text
}

const navigation = [
  { label: 'Dashboard', icon: LayoutDashboard },
  { label: 'Analyze PR', icon: GitPullRequest },
  { label: 'History', icon: History },
  { label: 'Settings', icon: Settings },
]

function App() {
  const [activePage, setActivePage] = useState('Dashboard')
  const [selectedPR, setSelectedPR] = useState(null)
  const [analysisResult, setAnalysisResult] = useState(null)
  const [isAnalyzing, setIsAnalyzing] = useState(false)
  const [analysisError, setAnalysisError] = useState('')
  // Which page the results were opened from ("Analyze PR" or "History"): drives
  // the sidebar highlight and where the back button returns to.
  const [resultsFrom, setResultsFrom] = useState('Analyze PR')
  const [savedAt, setSavedAt] = useState(null)

  const riskClass = (risk) => {
    if (risk === 'High') return 'risk-high'
    if (risk === 'Medium') return 'risk-medium'
    return 'risk-low'
  }

  const handleAnalyze = async (data) => {
    // The backend expects "owner/repository"; accept a pasted GitHub URL too.
    const payload = {
      ...data,
      repository: toOwnerRepo(data.repository),
      description: data.description?.trim() || null,
    }

    setSelectedPR(payload)
    setAnalysisResult(null)
    setAnalysisError('')
    setSavedAt(null)
    setResultsFrom('Analyze PR')
    setIsAnalyzing(true)
    setActivePage('Analysis Results')

    try {
      const result = await apiRequest('/api/v1/pull-request/analyze', {
        method: 'POST',
        body: payload,
      })
      setAnalysisResult(result)
    } catch (error) {
      console.error('Analysis error:', error)
      setAnalysisError(error.message || 'PR analysis failed.')
    } finally {
      setIsAnalyzing(false)
    }
  }

  // A saved report from the History page: show it without re-running the analysis.
  const openHistoryEntry = (entry) => {
    setSelectedPR(entry.request)
    setAnalysisResult(entry.result)
    setAnalysisError('')
    setIsAnalyzing(false)
    setSavedAt(entry.created_at)
    setResultsFrom('History')
    setActivePage('Analysis Results')
  }

  const handleBackToDashboard = () => {
    setActivePage('Dashboard')
  }

  return (
    <div className="app-shell">

      {/* SIDEBAR */}
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">
            <ShieldCheck size={22} />
          </div>
          <div>
            <h2>PR SENTINEL</h2>
            <span>AI-POWERED CODE REVIEW</span>
          </div>
        </div>

        <nav className="navigation">
          {navigation.map(({ label, icon: Icon }) => (
            <button
              key={label}
              onClick={() => setActivePage(label)}
              className={`nav-item ${
                activePage === label ||
                (activePage === 'Analysis Results' && label === resultsFrom)
                  ? 'active'
                  : ''
              }`}
            >
              <Icon size={19} />
              <span>{label}</span>

              {label === 'Analyze PR' && (
                <span className="nav-plus">
                  <Plus size={14} />
                </span>
              )}
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <div className="ai-status">
            <span className="status-dot" />
            <div>
              <strong>AI Engine Active</strong>
              <small>Ready for analysis</small>
            </div>
          </div>

          <div className="profile">
            <div className="avatar">N</div>
            <div>
              <strong>Developer</strong>
              <small>Prototype workspace</small>
            </div>
          </div>
        </div>
      </aside>

      {/* MAIN CONTENT */}
      <main className="main-content">

        {/* TOP BAR */}
        <header className="topbar">
          <div className="breadcrumb">
            <span>Workspace</span>
            <ChevronRight size={15} />
            <strong>{activePage}</strong>
          </div>

          <div className="topbar-actions">
            <span className="demo-label">DEMO ENVIRONMENT</span>

            <button className="icon-button" aria-label="Search">
              <Search size={19} />
            </button>

            <button className="icon-button" aria-label="Notifications">
              <Bell size={19} />
            </button>

            <div className="top-avatar">N</div>
          </div>
        </header>

        {/* DASHBOARD */}
        {activePage === 'Dashboard' && (
          <div className="dashboard">

            <section className="welcome-section">
              <div>
                <div className="eyebrow">
                  <span className="eyebrow-dot" />
                  INTELLIGENT CODE REVIEW
                </div>

                <h1>
                  Welcome to <span>PR Sentinel.</span>
                </h1>

                <p>
                  Your intelligent assistant for safer, smarter code reviews.
                  <br />
                  Understand changes. Detect risks. Merge with confidence.
                </p>
              </div>

              <button
                className="primary-button"
                onClick={() => setActivePage('Analyze PR')}
              >
                <Plus size={18} />
                Analyze New PR
                <ArrowUpRight size={16} />
              </button>
            </section>

            {/* STATISTICS */}
            <section className="stats-grid">

              <div className="stat-card">
                <div className="stat-top">
                  <div className="stat-icon purple">
                    <GitPullRequest size={20} />
                  </div>
                  <span className="stat-caption">SAMPLE DATA</span>
                </div>

                <p className="stat-title">Sample PRs</p>
                <h2>03</h2>
                <span className="stat-note">
                  Available for demonstration
                </span>
              </div>

              <div className="stat-card">
                <div className="stat-top">
                  <div className="stat-icon red">
                    <AlertTriangle size={20} />
                  </div>
                  <span className="stat-caption">DEMO PREVIEW</span>
                </div>

                <p className="stat-title">High Risk Examples</p>
                <h2>01</h2>
                <span className="stat-note">
                  Requires closer inspection
                </span>
              </div>

              <div className="stat-card">
                <div className="stat-top">
                  <div className="stat-icon green">
                    <CheckCircle2 size={20} />
                  </div>
                  <span className="stat-caption">DEMO PREVIEW</span>
                </div>

                <p className="stat-title">Low Risk Examples</p>
                <h2>01</h2>
                <span className="stat-note">
                  Minimal changes detected
                </span>
              </div>

            </section>

            {/* RECENT PRs AND INSIGHTS */}
            <section className="content-grid">

              <div className="panel recent-panel">
                <div className="panel-heading">
                  <div>
                    <h3>Sample Pull Requests</h3>
                    <p>Explore the PRs available in our demo.</p>
                  </div>

                  <button
                    className="text-button"
                    onClick={() => setActivePage('History')}
                  >
                    View all <ArrowRight size={15} />
                  </button>
                </div>

                <div className="pr-list">
                  {samplePRs.map((pr) => {
                    const Icon = pr.icon

                    return (
                      <div className="pr-row" key={pr.id}>
                        <div className="pr-file-icon">
                          <Icon size={19} />
                        </div>

                        <div className="pr-details">
                          <strong>{pr.title}</strong>
                          <span>
                            {pr.repo} · {pr.id} · {pr.author}
                          </span>
                        </div>

                        <span className={`risk-badge ${riskClass(pr.risk)}`}>
                          {pr.risk} Risk
                        </span>

                        <button
                          className="row-arrow"
                          onClick={() => setActivePage('Analyze PR')}
                          aria-label={`Explore ${pr.title}`}
                        >
                          <ArrowUpRight size={17} />
                        </button>
                      </div>
                    )
                  })}
                </div>
              </div>

              <div className="panel insight-panel">
                <div className="insight-heading">
                  <div className="insight-icon">
                    <Activity size={20} />
                  </div>
                  <span>HOW IT WORKS</span>
                </div>

                <h3>
                  Smarter reviews.
                  <br />
                  <span>Safer merges.</span>
                </h3>

                <p>
                  PR Sentinel combines AI code review, impact analysis,
                  diff analysis and security scanning to help developers
                  understand every change.
                </p>

                <div className="feature-list">
                  <div>
                    <CheckCircle2 size={16} />
                    AI-powered code review
                  </div>
                  <div>
                    <CheckCircle2 size={16} />
                    Dependency impact analysis
                  </div>
                  <div>
                    <CheckCircle2 size={16} />
                    Security risk detection
                  </div>
                  <div>
                    <CheckCircle2 size={16} />
                    Change analysis
                  </div>
                </div>

                <button
                  className="insight-button"
                  onClick={() => setActivePage('Analyze PR')}
                >
                  Start an analysis <ArrowRight size={16} />
                </button>
              </div>

            </section>

            <footer className="footer">
              <span>
                PR SENTINEL <span className="footer-separator">/</span> PROTOTYPE
              </span>

              <span>
                <Clock3 size={13} />
                Sample data · Not live GitHub data
              </span>
            </footer>

          </div>
        )}

        {/* ANALYZE PR PAGE */}
        {activePage === 'Analyze PR' && (
          <AnalyzePR
            onBack={handleBackToDashboard}
            onAnalyze={handleAnalyze}
          />
        )}

        {/* ANALYSIS RESULTS PAGE */}
        {activePage === 'Analysis Results' && (
          <AnalysisResults
            request={selectedPR}
            result={analysisResult}
            loading={isAnalyzing}
            error={analysisError}
            savedAt={savedAt}
            backLabel={resultsFrom === 'History' ? 'Back to History' : 'Back to Dashboard'}
            onBack={() => setActivePage(resultsFrom === 'History' ? 'History' : 'Dashboard')}
          />
        )}

        {/* HISTORY PAGE */}
        {activePage === 'History' && (
          <HistoryPage
            onOpen={openHistoryEntry}
            onNewAnalysis={() => setActivePage('Analyze PR')}
          />
        )}

        {/* SETTINGS PAGE */}
        {activePage === 'Settings' && (
          <div className="placeholder-page">
            <div className="placeholder-icon">
              <Settings size={28} />
            </div>

            <h1>Settings</h1>

            <p>
              Application preferences and configuration options
              will be available here.
            </p>

            <button
              className="primary-button"
              onClick={() => setActivePage('Dashboard')}
            >
              Back to Dashboard <ArrowRight size={16} />
            </button>
          </div>
        )}

      </main>
    </div>
  )
}

export default App
