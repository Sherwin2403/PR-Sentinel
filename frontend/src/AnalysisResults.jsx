
import { useEffect, useState } from 'react'
import {
  ArrowLeft,
  GitPullRequest,
  ShieldCheck,
  AlertTriangle,
  CheckCircle2,
  FileCode2,
  Network,
  Sparkles,
  Activity,
  LoaderCircle,
  Bug,
  ChevronDown,
} from 'lucide-react'

const SEVERITY_ORDER = ['critical', 'high', 'medium', 'low']

const SOURCE_LABEL = {
  static: 'Rule',
  ai: 'AI',
  'static+ai': 'Rule + AI',
}

const capitalize = (text) =>
  text ? text.charAt(0).toUpperCase() + text.slice(1) : text

const riskClassFor = (level) =>
  ({ low: 'risk-low', medium: 'risk-medium', high: 'risk-high', critical: 'risk-high' })[
    (level || '').toLowerCase()
  ] || ''

const formatContent = (content) => {
  if (content === undefined || content === null) {
    return 'No data returned for this section.'
  }
  return typeof content === 'string' ? content : JSON.stringify(content, null, 2)
}

function ElapsedTimer() {
  const [seconds, setSeconds] = useState(0)
  useEffect(() => {
    const id = setInterval(() => setSeconds((s) => s + 1), 1000)
    return () => clearInterval(id)
  }, [])
  return <>{seconds}s</>
}

function IssueList({ issues }) {
  if (!issues.length) {
    return (
      <div className="empty-findings">
        <CheckCircle2 size={18} />
        No issues found in this change.
      </div>
    )
  }

  const sorted = [...issues].sort(
    (a, b) => SEVERITY_ORDER.indexOf(a.severity) - SEVERITY_ORDER.indexOf(b.severity)
  )

  return (
    <ol className="issue-list">
      {sorted.map((issue, index) => (
        <li className="issue" key={`${issue.file}:${issue.line}:${issue.rule}:${index}`}>
          <div className="issue-top">
            <span className={`severity-chip severity-${issue.severity}`}>
              {issue.severity}
            </span>
            <span className="issue-location">
              {issue.file || 'unknown file'}
              {issue.line ? `:${issue.line}` : ''}
            </span>
            <span className="issue-tags">
              {issue.category}
              {' · '}
              {SOURCE_LABEL[issue.source] || issue.source}
            </span>
          </div>

          <p className="issue-description">{issue.description}</p>

          {issue.evidence && <pre className="issue-evidence">{issue.evidence}</pre>}

          {issue.suggestion && (
            <p className="issue-fix">
              <strong>Fix:</strong> {issue.suggestion}
            </p>
          )}
        </li>
      ))}
    </ol>
  )
}

function ChangedFiles({ changes }) {
  const files = changes?.files || []
  if (!files.length) return <p className="muted-note">No files detected in the diff.</p>

  return (
    <>
      <div className="change-totals">
        <span>{changes.files_changed} file(s)</span>
        <span className="added">+{changes.lines_added}</span>
        <span className="removed">-{changes.lines_removed}</span>
      </div>
      <ul className="file-list">
        {files.map((file) => (
          <li key={`${file.old_path || ''}->${file.path}`}>
            <span className="file-path">
              {file.status === 'renamed' && file.old_path ? `${file.old_path} → ` : ''}
              {file.path}
            </span>
            <span className="file-tags">
              <span className="tag">{file.language}</span>
              {file.status !== 'modified' && <span className="tag">{file.status}</span>}
              {file.legacy_language && <span className="tag tag-legacy">legacy</span>}
              {file.generated && <span className="tag">generated · skipped</span>}
              {file.sensitive && <span className="tag tag-sensitive">sensitive</span>}
              <span className="added">+{file.lines_added}</span>
              <span className="removed">-{file.lines_removed}</span>
            </span>
          </li>
        ))}
      </ul>
    </>
  )
}

function DependencySummary({ data }) {
  if (!data) return <p className="muted-note">No data returned for this section.</p>
  if (data.status !== 'completed') {
    return (
      <p className="muted-note">
        {capitalize(data.status || 'unknown')}: {data.reason || 'no details.'}
      </p>
    )
  }

  const results = data.analysis || []
  return (
    <>
      <div className="change-totals">
        <span>{data.total_nodes} functions mapped</span>
        <span>{data.total_dependencies} dependencies</span>
      </div>
      {results.length === 0 ? (
        <p className="muted-note">No changed functions were found in the project graph.</p>
      ) : (
        <ul className="file-list">
          {results.map((item) => (
            <li key={item.changed_function}>
              <span className="file-path">{item.changed_function}</span>
              <span className="file-tags">
                {item.found
                  ? `${item.impact_count ?? item.affected_functions.length} affected`
                  : 'not in graph'}
              </span>
              {item.affected_functions?.length > 0 && (
                <span className="affected">{item.affected_functions.join(', ')}</span>
              )}
            </li>
          ))}
        </ul>
      )}
    </>
  )
}

function RawSection({ title, description, icon: Icon, content }) {
  return (
    <section className="result-card">
      <div className="result-card-heading">
        <div className="result-card-icon">
          <Icon size={19} />
        </div>
        <div>
          <h3>{title}</h3>
          <p>{description}</p>
        </div>
      </div>
      <pre className="result-content">{formatContent(content)}</pre>
    </section>
  )
}

function AnalysisResults({ request, result, loading, error, onBack }) {
  const report = result || {}
  const aiReview = report.ai_review || {}
  const issues = aiReview.issues || []
  const ai = aiReview.ai || {}
  const riskLevel = aiReview.risk_level || 'Unknown'

  return (
    <div className="results-page">
      <button className="back-button" onClick={onBack}>
        <ArrowLeft size={17} />
        Back to Dashboard
      </button>

      <div className="results-heading">
        <div className="results-heading-icon">
          <Activity size={23} />
        </div>

        <div>
          <div className="eyebrow">
            <Sparkles size={13} />
            ANALYSIS REPORT
          </div>
          <h1>Pull Request Results</h1>
          <p>Here's the analysis report for your submitted pull request.</p>
        </div>
      </div>

      <section className="results-overview">
        <div className="results-overview-top">
          <div>
            <span className="results-label">REPOSITORY</span>
            <h2>{request?.repository || report.repository}</h2>
          </div>

          {!loading && result && (
            <span className={`risk-badge ${riskClassFor(riskLevel)}`}>
              <AlertTriangle size={14} />
              {capitalize(riskLevel)} Risk
              {typeof aiReview.risk_score === 'number' && (
                <span className="risk-score">{aiReview.risk_score}/100</span>
              )}
            </span>
          )}
        </div>

        <h3>{request?.title || 'Pull Request'}</h3>

        <div className="results-meta">
          <span>
            <GitPullRequest size={15} />
            PR #{request?.pr_number || report.pr_number}
          </span>
          <span>
            {request?.head_branch || 'head'}
            {' → '}
            {request?.base_branch || 'main'}
          </span>
        </div>
      </section>

      {loading && (
        <div className="results-summary">
          <div className="summary-heading">
            <LoaderCircle size={20} className="spin" />
            <h3>
              Analysis in progress... <ElapsedTimer />
            </h3>
          </div>
          <p>
            PR Sentinel is examining your pull request. The local AI model can
            take from a few seconds up to a couple of minutes on large changes.
          </p>
        </div>
      )}

      {error && (
        <div className="form-error">
          <AlertTriangle size={17} />
          {error}
        </div>
      )}

      {result && (
        <>
          <section className="results-summary">
            <div className="summary-heading">
              <Sparkles size={19} />
              <h3>AI Summary</h3>
            </div>

            <p>{aiReview.summary || report.message || 'No summary was returned.'}</p>

            {aiReview.risk_factors?.length > 0 && (
              <ul className="risk-factors">
                {aiReview.risk_factors.map((factor) => (
                  <li key={factor}>{factor}</li>
                ))}
              </ul>
            )}

            <div className="ai-engine-status">
              <strong>AI Engine:</strong> {ai.status || 'Not reported'}
              {ai.model && <> · Model: {ai.model}</>}
              {typeof ai.latency_ms === 'number' && (
                <> · {(ai.latency_ms / 1000).toFixed(1)}s</>
              )}
              {ai.chunks_total > 1 && (
                <> · reviewed {ai.chunks_reviewed} of {ai.chunks_total} parts</>
              )}
            </div>

            {(ai.status === 'unavailable' || ai.status === 'invalid_output') && (
              <p className="ai-warning">
                The AI model could not review this change, so the findings below
                come from the rule-based checks only.
                {ai.detail && <> ({ai.detail})</>}
              </p>
            )}
          </section>

          <div className="results-section-heading results-findings-heading">
            <div>
              <h2>Findings ({issues.length})</h2>
              <p>Problems found by the rule checks and the AI review, most severe first.</p>
            </div>
          </div>

          <section className="result-card findings-card">
            <IssueList issues={issues} />
          </section>

          <div className="results-section-heading results-findings-heading">
            <div>
              <h2>Analysis Breakdown</h2>
              <p>Explore the findings from each analysis module.</p>
            </div>
          </div>

          <div className="results-grid">
            <section className="result-card">
              <div className="result-card-heading">
                <div className="result-card-icon">
                  <FileCode2 size={19} />
                </div>
                <div>
                  <h3>Changed Files</h3>
                  <p>Files, languages and line counts in this change.</p>
                </div>
              </div>
              <ChangedFiles changes={aiReview.changes} />
            </section>

            <section className="result-card">
              <div className="result-card-heading">
                <div className="result-card-icon">
                  <Network size={19} />
                </div>
                <div>
                  <h3>Dependency Analysis</h3>
                  <p>Functions that call the changed code.</p>
                </div>
              </div>
              <DependencySummary data={report.dependency_analysis} />
            </section>

            <RawSection
              title="Impact Analysis"
              description="Potentially affected components and dependencies."
              icon={Bug}
              content={report.impact_analysis}
            />

            <RawSection
              title="Security Analysis"
              description="Potential vulnerabilities and security concerns."
              icon={ShieldCheck}
              content={report.security_analysis}
            />
          </div>

          <details className="raw-json">
            <summary>
              <ChevronDown size={15} />
              Full JSON response
            </summary>
            <pre className="result-content">{formatContent(report)}</pre>
          </details>

          <div className="results-footer">
            <div>
              <CheckCircle2 size={17} />
              {report.message || 'Analysis completed'}
            </div>

            <button className="primary-button" onClick={onBack}>
              Back to Dashboard
              <ArrowLeft size={16} />
            </button>
          </div>
        </>
      )}
    </div>
  )
}

export default AnalysisResults
