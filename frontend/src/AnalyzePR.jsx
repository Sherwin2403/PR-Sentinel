
import { useState } from 'react'
import {
  GitPullRequest,
  ArrowLeft,
  ArrowRight,
  FileCode2,
  GitBranch,
  Info,
  Sparkles,
  Upload,
} from 'lucide-react'

function AnalyzePR({ onBack, onAnalyze }) {
  const [form, setForm] = useState({
    repository: '',
    pr_number: '',
    title: '',
    description: '',
    base_branch: 'main',
    head_branch: '',
    diff: '',
  })

  const [error, setError] = useState('')

  const updateField = (field, value) => {
    setForm((previous) => ({
      ...previous,
      [field]: value,
    }))
  }

  const handleSubmit = (event) => {
    event.preventDefault()
    setError('')

    if (
      !form.repository.trim() ||
      !form.pr_number ||
      !form.title.trim() ||
      !form.head_branch.trim() ||
      !form.diff.trim()
    ) {
      setError('Please complete all required fields before continuing.')
      return
    }

    onAnalyze?.({
      ...form,
      pr_number: Number(form.pr_number),
    })
  }

  return (
    <div className="analyze-page">
      <button className="back-button" onClick={onBack}>
        <ArrowLeft size={17} />
        Back to Dashboard
      </button>

      <div className="analyze-heading">
        <div className="analyze-heading-icon">
          <GitPullRequest size={24} />
        </div>
        <div>
          <div className="eyebrow">
            <Sparkles size={13} />
            INTELLIGENT CODE REVIEW
          </div>
          <h1>Analyze a Pull Request</h1>
          <p>
            Submit your pull request details and let PR Sentinel
            identify potential issues and risks.
          </p>
        </div>
      </div>

      <form className="analyze-form" onSubmit={handleSubmit}>
        <section className="form-section">
          <div className="form-section-heading">
            <div className="section-number">01</div>
            <div>
              <h3>Repository Details</h3>
              <p>Tell us which repository contains your changes.</p>
            </div>
          </div>

          <label className="field-label">
            Repository URL <span>*</span>
          </label>
          <div className="input-with-icon">
            <GitBranch size={18} />
            <input
              type="text"
              placeholder="https://github.com/username/repository"
              value={form.repository}
              onChange={(e) => updateField('repository', e.target.value)}
            />
          </div>

          <div className="form-two-columns">
            <div>
              <label className="field-label">
                Pull Request Number <span>*</span>
              </label>
              <input
                type="number"
                min="0"
                placeholder="e.g. 42"
                value={form.pr_number}
                onChange={(e) => updateField('pr_number', e.target.value)}
              />
            </div>

            <div>
              <label className="field-label">
                Pull Request Title <span>*</span>
              </label>
              <input
                type="text"
                placeholder="e.g. Update authentication logic"
                value={form.title}
                onChange={(e) => updateField('title', e.target.value)}
              />
            </div>
          </div>

          <label className="field-label">Description</label>
          <textarea
            rows="3"
            placeholder="Briefly describe what this pull request changes..."
            value={form.description}
            onChange={(e) => updateField('description', e.target.value)}
          />
        </section>

        <section className="form-section">
          <div className="form-section-heading">
            <div className="section-number">02</div>
            <div>
              <h3>Branch Information</h3>
              <p>Specify the branches involved in this pull request.</p>
            </div>
          </div>

          <div className="form-two-columns">
            <div>
              <label className="field-label">
                Base Branch <span>*</span>
              </label>
              <input
                type="text"
                placeholder="main"
                value={form.base_branch}
                onChange={(e) => updateField('base_branch', e.target.value)}
              />
            </div>

            <div>
              <label className="field-label">
                Head Branch <span>*</span>
              </label>
              <input
                type="text"
                placeholder="feature/new-changes"
                value={form.head_branch}
                onChange={(e) => updateField('head_branch', e.target.value)}
              />
            </div>
          </div>
        </section>

        <section className="form-section">
          <div className="form-section-heading">
            <div className="section-number">03</div>
            <div>
              <h3>Pull Request Diff</h3>
              <p>Provide the code changes you want PR Sentinel to inspect.</p>
            </div>
          </div>

          <label className="field-label">
            Unified Diff <span>*</span>
          </label>

          <div className="diff-input-wrapper">
            <div className="diff-toolbar">
              <div>
                <FileCode2 size={15} />
                <span>DIFF INPUT</span>
              </div>
              <span>Unified diff format</span>
            </div>

            <textarea
              className="diff-textarea"
              rows="11"
              placeholder={`diff --git a/example.py b/example.py
index 1234567..abcdefg 100644
--- a/example.py
+++ b/example.py
@@ -1,3 +1,4 @@
 def hello():
-    print("Hello")
+    print("Hello PR Sentinel")
`}
              value={form.diff}
              onChange={(e) => updateField('diff', e.target.value)}
            />
          </div>

          <div className="diff-hint">
            <Info size={15} />
            Paste the unified Git diff, including the changed lines.
          </div>
        </section>

        {error && <div className="form-error">{error}</div>}

        <div className="form-footer">
          <div className="required-note">* Required fields</div>
          <div className="form-actions">
            <button type="button" className="cancel-button" onClick={onBack}>
              Cancel
            </button>
            <button type="submit" className="primary-button">
              <Sparkles size={17} />
              Analyze Pull Request
              <ArrowRight size={16} />
            </button>
          </div>
        </div>
      </form>
    </div>
  )
}

export default AnalyzePR
