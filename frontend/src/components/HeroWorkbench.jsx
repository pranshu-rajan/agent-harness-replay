import { useRef } from 'react'
import { useGSAP } from '@gsap/react'
import gsap from 'gsap'
import {
  CheckCircle2,
  FileCode2,
  FolderGit2,
  Play,
  ShieldAlert,
  Sparkles,
  Upload,
  Wrench,
} from 'lucide-react'
import { Highlight, themes } from 'prism-react-renderer'

const DEMO_BUGGY = `def sum_inclusive(n: int) -> int:
    """Return sum of 1..n inclusive."""
    total = 0
    for i in range(1, n):  # stops 1 early!
        total += i
    return total`

const DEMO_FIXED = `def sum_inclusive(n: int) -> int:
    """Return sum of 1..n inclusive."""
    total = 0
    for i in range(1, n + 1):  # verified fix
        total += i
    return total`

export default function HeroWorkbench({
  theme,
  devMode,
  sourceMode,
  setSourceMode,
  workspace,
  setWorkspace,
  testCmd,
  setTestCmd,
  bugDescription,
  setBugDescription,
  model,
  setModel,
  apiKey,
  setApiKey,
  customFileName,
  setCustomFileName,
  customCode,
  setCustomCode,
  customTestName,
  setCustomTestName,
  customTest,
  setCustomTest,
  githubUrl,
  setGithubUrl,
  busy,
  activeResult,
  error,
  onVerify,
  onFix,
}) {
  const heroRef = useRef(null)

  useGSAP(
    () => {
      gsap.from('.hero-stagger', {
        y: 16,
        opacity: 0,
        duration: 0.55,
        stagger: 0.08,
        ease: 'power2.out',
      })
    },
    { scope: heroRef }
  )

  const handleFileUpload = async (e) => {
    const fileList = Array.from(e.target.files || [])
    for (const f of fileList) {
      const text = await f.text()
      if (f.name.startsWith('test_') || f.name.includes('.test.')) {
        setCustomTestName(f.name)
        setCustomTest(text)
      } else {
        setCustomFileName(f.name)
        setCustomCode(text)
      }
    }
    e.target.value = ''
  }

  const isFixed = Boolean(activeResult?.passed)

  // Determine what code to show in the live preview card
  let previewFileName = 'sample_workspace / buggy_math.py'
  let previewCode = isFixed ? DEMO_FIXED : DEMO_BUGGY
  let previewLang = 'python'

  if (sourceMode === 'paste') {
    previewFileName = customFileName || 'main.py'
    if (isFixed && activeResult?.updated_files?.[previewFileName]) {
      previewCode = activeResult.updated_files[previewFileName]
    } else {
      previewCode = customCode
    }
    previewLang = previewFileName.endsWith('.py') ? 'python' : 'cpp'
  } else if (sourceMode === 'github') {
    const firstUpdated = activeResult?.updated_files
      ? Object.entries(activeResult.updated_files)[0]
      : null
    if (firstUpdated) {
      previewFileName = firstUpdated[0]
      previewCode = firstUpdated[1]
      previewLang = previewFileName.endsWith('.py') ? 'python' : 'cpp'
    } else {
      previewFileName = githubUrl ? githubUrl.replace('https://github.com/', '') : 'GitHub Repo'
      previewCode =
        '// Paste a public GitHub URL on the left (e.g. https://github.com/user/repo)\n' +
        '// Click "Scan for Bugs" or "Auto-Fix & Prove It Works"\n' +
        '// The repaired source file will appear here once verified.'
      previewLang = 'cpp'
    }
  }

  return (
    <section className="hero-grid" ref={heroRef}>
      <div>
        <div className="eyebrow hero-stagger">Verified Software Maintenance</div>
        <h1 className="hero-title hero-stagger">
          AI that fixes software bugs—and proves the fix works before shipping.
        </h1>
        <p className="hero-sub hero-stagger">
          Standard AI coding tools guess a change and hope nothing breaks. Harness Replay tests
          every edit against real automated checks, remembers recurring errors to save cost, and
          undoes any change that fails verification.
        </p>

        <div className="workbench-box hero-stagger">
          <div className="source-tabs">
            <button
              type="button"
              className={`source-tab ${sourceMode === 'demo' ? 'active' : ''}`}
              onClick={() => setSourceMode('demo')}
            >
              <Sparkles size={13} /> Demo Project
            </button>
            <button
              type="button"
              className={`source-tab ${sourceMode === 'paste' ? 'active' : ''}`}
              onClick={() => setSourceMode('paste')}
            >
              <FileCode2 size={13} /> Paste / Upload Code
            </button>
            <button
              type="button"
              className={`source-tab ${sourceMode === 'github' ? 'active' : ''}`}
              onClick={() => setSourceMode('github')}
            >
              <FolderGit2 size={13} /> GitHub Repo
            </button>
          </div>

          {sourceMode === 'paste' && (
            <div style={{ marginBottom: 12 }}>
              <div className="upload-row">
                <span className="field-label" style={{ margin: 0 }}>
                  Paste your code or upload `.py` / `.cpp` files:
                </span>
                <label className="upload-label">
                  <Upload size={13} /> Upload Files
                  <input
                    type="file"
                    multiple
                    accept=".py,.cpp,.cc,.c,.h,.hpp,.txt"
                    style={{ display: 'none' }}
                    onChange={handleFileUpload}
                  />
                </label>
              </div>
              <div className="dev-fields" style={{ marginTop: 0, paddingTop: 0, borderTop: 'none' }}>
                <label className="field-label">
                  Source File Name
                  <input
                    className="input mono"
                    value={customFileName}
                    onChange={(e) => setCustomFileName(e.target.value)}
                  />
                </label>
                <label className="field-label">
                  Test File Name
                  <input
                    className="input mono"
                    value={customTestName}
                    onChange={(e) => setCustomTestName(e.target.value)}
                  />
                </label>
              </div>
              <label className="field-label" style={{ marginTop: 8 }}>
                Source Code
                <textarea
                  className="textarea mono"
                  rows={3}
                  value={customCode}
                  onChange={(e) => setCustomCode(e.target.value)}
                />
              </label>
              <label className="field-label" style={{ marginTop: 8 }}>
                Test Code (optional for C++)
                <textarea
                  className="textarea mono"
                  rows={3}
                  value={customTest}
                  onChange={(e) => setCustomTest(e.target.value)}
                />
              </label>
            </div>
          )}

          {sourceMode === 'github' && (
            <label className="field-label" style={{ marginBottom: 12 }}>
              Public GitHub Repository URL
              <input
                className="input mono"
                value={githubUrl}
                onChange={(e) => setGithubUrl(e.target.value)}
                placeholder="https://github.com/owner/repo"
              />
            </label>
          )}

          <label className="field-label">
            Describe the problem in plain English
            <textarea
              className="textarea"
              rows={2}
              value={bugDescription}
              onChange={(e) => setBugDescription(e.target.value)}
              placeholder="Describe what is broken..."
            />
          </label>

          {devMode && (
            <div className="dev-fields">
              {sourceMode === 'demo' && (
                <label className="field-label">
                  Workspace Folder
                  <input
                    className="input mono"
                    value={workspace}
                    onChange={(e) => setWorkspace(e.target.value)}
                  />
                </label>
              )}
              <label className="field-label">
                Verification Command
                <input
                  className="input mono"
                  value={testCmd}
                  onChange={(e) => setTestCmd(e.target.value)}
                />
              </label>
              <label className="field-label">
                AI Model
                <select
                  className="select"
                  value={model}
                  onChange={(e) => setModel(e.target.value)}
                >
                  <option value="openai/gpt-oss-120b">Groq · openai/gpt-oss-120b</option>
                  <option value="gemini-3-flash-preview">Gemini · gemini-3-flash-preview</option>
                </select>
              </label>
              <label className="field-label">
                X-API-Key (optional)
                <input
                  className="input mono"
                  type="password"
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                  placeholder="Optional"
                />
              </label>
            </div>
          )}

          <div className="action-row">
            <button type="button" className="btn btn-secondary" onClick={onVerify} disabled={busy}>
              <Play size={15} />
              {busy ? 'Checking...' : '1. Scan for Bugs (Free)'}
            </button>
            <button type="button" className="btn btn-primary" onClick={onFix} disabled={busy}>
              <Wrench size={15} />
              {busy ? 'Running Safety Loop...' : '2. Auto-Fix & Prove It Works'}
            </button>
          </div>

          {error && <div className="error-alert">{error}</div>}
        </div>
      </div>

      <div className="code-card hero-stagger">
        <div className="code-header">
          <span>{previewFileName}</span>
          <span className={`test-pill ${isFixed ? 'pass' : 'fail'}`}>
            {isFixed ? (
              <>
                <CheckCircle2 size={13} /> Tests Passed · PASS
              </>
            ) : (
              <>
                <ShieldAlert size={13} />
                {sourceMode === 'demo' ? 'sum_inclusive(5) == 10 (Expected 15)' : 'Unverified'}
              </>
            )}
          </span>
        </div>

        <Highlight
          theme={theme === 'light' ? themes.github : themes.vsDark}
          code={previewCode}
          language={previewLang}
        >
          {({ tokens, getLineProps, getTokenProps }) => (
            <pre className="code-pre">
              {tokens.map((line, i) => {
                const isDemoLine = sourceMode === 'demo' && i === 3
                const cls = isDemoLine ? (isFixed ? 'highlight-fix' : 'highlight-bug') : ''
                return (
                  <div key={i} {...getLineProps({ line })} className={`code-line ${cls}`}>
                    <span className="line-no">{i + 1}</span>
                    <span>
                      {line.map((token, key) => (
                        <span key={key} {...getTokenProps({ token })} />
                      ))}
                    </span>
                  </div>
                )
              })}
            </pre>
          )}
        </Highlight>

        <div className="code-footer">
          <span>
            {isFixed
              ? 'Verified by automated tests. Safe to ship.'
              : 'Live preview updates with your repaired code once verified.'}
          </span>
          <span className="mono">{isFixed ? '100% Verified' : 'Needs Check'}</span>
        </div>
      </div>
    </section>
  )
}
