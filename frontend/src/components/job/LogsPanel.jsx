import { useEffect, useMemo, useRef, useState } from 'react';
import Icon from '../ui/Icon';
import StatusBadge from '../ui/StatusBadge';
import cx from '../../utils/classNames';
import { NO_STAGE } from '../../utils/jenkinsLog';
import { copyToClipboard, notify } from '../../utils/notify';

function LogLine({ line }) {
  return (
    <div className={cx('log-line', `log-line--${line.tone}`)}>
      <span className="log-line__number">{line.number}</span>
      {line.text || ' '}
    </div>
  );
}

/**
 * Jenkins console output with search, follow, copy and download. Shows one stage when
 * `activeStage` is set (picked on the stage line), or everything when it's null.
 * lines: [{ number, stage, tone, text }] from parseJenkinsLog; `live` while the build runs.
 */
export default function LogsPanel({ lines, activeStage, failedStage, onShowAll, fileName, rawText, live }) {
  const [query, setQuery] = useState('');
  const [follow, setFollow] = useState(true);
  const viewerRef = useRef(null);

  const visibleLines = useMemo(() => {
    const needle = query.trim().toLowerCase();
    // Jenkins prints why a build failed after the stage has closed: keep that with the failed stage.
    const inStage = (line) =>
      !activeStage ||
      line.stage === activeStage ||
      (activeStage === failedStage && line.stage === NO_STAGE && line.tone === 'error');
    return lines.filter(
      (line) =>
        inStage(line) &&
        (!needle || line.text.toLowerCase().includes(needle)),
    );
  }, [lines, activeStage, failedStage, query]);

  useEffect(() => {
    if (follow && viewerRef.current) {
      viewerRef.current.scrollTop = viewerRef.current.scrollHeight;
    }
  }, [follow, visibleLines]);

  const copyLogs = async () => {
    const copied = await copyToClipboard(visibleLines.map((line) => line.text).join('\n'));
    notify(copied ? 'Log copied to clipboard.' : "Couldn't copy the log.");
  };

  const downloadLog = () => {
    const url = URL.createObjectURL(new Blob([rawText], { type: 'text/plain' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = fileName;
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="logs-panel">
      <div className="logs-panel__tabs">
        <h2 className="logs-panel__title">
          Build log
          {live && <StatusBadge status="building" label="Live" />}
        </h2>
        <div className="logs-tools">
          <label className="checkbox-label">
            <input
              type="checkbox"
              className="checkbox checkbox--inline"
              checked={follow}
              onChange={(event) => setFollow(event.target.checked)}
            />
            Follow output
          </label>
          <button type="button" className="logs-tool" onClick={copyLogs}>
            <Icon name="content_copy" size="xs" /> Copy
          </button>
          <button type="button" className="logs-tool" onClick={downloadLog}>
            <Icon name="download" size="xs" /> Download
          </button>
        </div>
      </div>

      <div className="log-filter-bar">
        <div className="log-filter-bar__group">
          <span className="log-filter-bar__label">{activeStage ?? 'All stages'}</span>
          {activeStage && (
            <button type="button" className="log-filter is-active" onClick={onShowAll}>
              Show the whole log
            </button>
          )}
        </div>
        <input
          type="text"
          className="log-search"
          placeholder="Search this log"
          aria-label="Search logs"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
      </div>

      <div className="terminal log-viewer dark-scroll" ref={viewerRef}>
        {visibleLines.length > 0 ? (
          visibleLines.map((line) => <LogLine key={line.number} line={line} />)
        ) : (
          <div className="log-line log-line--muted">
            {lines.length ? 'No lines match. Clear the search or show the whole log.' : 'Waiting for output…'}
          </div>
        )}
      </div>
    </div>
  );
}
