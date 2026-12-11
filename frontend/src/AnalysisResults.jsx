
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
} from 'lucide-react'

function AnalysisResults({
  request,
  result,
  loading,
  error,
  onBack,
}) {
  const report = result || {}
  const aiReview = report.ai_review || {}

  const riskLevel = aiReview.risk_level || 'Unknown'

  const riskClass =
    riskLevel.toLowerCase() === 'low'
      ? 'risk-low'
      : riskLevel.toLowerCase() === 'medium'
        ? 'risk-medium'
        : riskLevel.toLowerCase() === 'high'
          ? 'risk-high'
          : ''

  const formatContent = (content) => {
    if (content === undefined || content === null) {
      return 'No data returned for this section.'
    }

    if (typeof content === 'string') {
      return content
    }

    return JSON.stringify(content, null, 2)
  }

  const sections = [
    {
      title: 'AI Code Review',
      description: 'Code quality observations and recommendations.',
      icon: Sparkles,
      content: report.ai_review,
    },
    {
      title: 'Diff Analysis',
      description: 'A breakdown of submitted code changes.',
      icon: FileCode2,
      content: report.diff_analysis,
    },
    {
      title: 'Impact Analysis',
      description: 'Potentially affected components and dependencies.',
      icon: Network,
      content: report.impact_analysis,
    },
    {
      title: 'Security Analysis',
      description: 'Potential vulnerabilities and security concerns.',
      icon: ShieldCheck,
      content: report.security_analysis,
    },
  ]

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
          <p>
            Here's the analysis report for your submitted pull request.
          </p>
        </div>
      </div>

      <section className="results-overview">
        <div className="results-overview-top">
          <div>
            <span className="results-label">REPOSITORY</span>
            <h2>{request?.repository || report.repository}</h2>
          </div>

          {!loading && result && (
            <span className={`risk-badge ${riskClass}`}>
              <AlertTriangle size={14} />
              {riskLevel} Risk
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
            <LoaderCircle size={20} />
            <h3>Analysis in progress...</h3>
          </div>
          <p>
            PR Sentinel is examining your pull request. Please wait.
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
          <div className="results-section-heading">
            <div>
              <h2>Analysis Breakdown</h2>
              <p>Explore the findings from each analysis module.</p>
            </div>
          </div>

          <div className="results-grid">
            {sections.map((section) => {
              const Icon = section.icon

              return (
                <section className="result-card" key={section.title}>
                  <div className="result-card-heading">
                    <div className="result-card-icon">
                      <Icon size={19} />
                    </div>
                    <div>
                      <h3>{section.title}</h3>
                      <p>{section.description}</p>
                    </div>
                  </div>

                  <pre className="result-content">
                    {formatContent(section.content)}
                  </pre>
                </section>
              )
            })}
          </div>

          <section className="results-summary">
            <div className="summary-heading">
              <Sparkles size={19} />
              <h3>AI Summary</h3>
            </div>

            <p>
              {aiReview.summary ||
                report.message ||
                'No summary was returned.'}
            </p>

            <div className="ai-engine-status">
              <strong>AI Engine:</strong>{' '}
              {aiReview.ai?.status || 'Not reported'}
              {aiReview.ai?.model && (
                <> · Model: {aiReview.ai.model}</>
              )}
            </div>

            {aiReview.ai?.status === 'unavailable' && (
              <p className="ai-warning">
                The AI model was unavailable during this analysis.
                The displayed review data may come from fallback
                analysis rather than an actual model-generated review.
              </p>
            )}
          </section>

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
