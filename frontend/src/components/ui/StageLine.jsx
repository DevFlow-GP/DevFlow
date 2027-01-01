import Icon from './Icon';

const STATE_DISPLAY = {
  done: { icon: 'check', label: 'Done' },
  skipped: { icon: 'remove', label: 'Skipped' },
  running: { icon: 'progress_activity', label: 'Running' },
  failed: { icon: 'close', label: 'Failed' },
  aborted: { icon: 'stop', label: 'Aborted' },
};

/**
 * A build drawn as one line through its stages; the line stops where the build stopped.
 * stages: [{ name, state: done | skipped | running | failed | aborted | pending, reason }]
 * `pendingLabel` is what stages that haven't run say. With `onSelect(name)`, the
 * stages that ran are toggle buttons and `selected` is the active one.
 */
export default function StageLine({ stages, pendingLabel = 'Waiting', selected, onSelect }) {
  return (
    <ol className="stage-line">
      {stages.map(({ name, state }) => {
        const display = STATE_DISPLAY[state];
        const content = (
          <>
            <span className="stage-stop__node">{display && <Icon name={display.icon} />}</span>
            <span className="stage-stop__name">{name}</span>
            <span className="stage-stop__state">{display?.label ?? pendingLabel}</span>
          </>
        );
        return (
          <li key={name} className={`stage-stop stage-stop--${state}`}>
            {onSelect ? (
              <button
                type="button"
                className="stage-stop__button"
                aria-pressed={selected === name}
                disabled={state === 'pending'}
                onClick={() => onSelect(name)}
              >
                {content}
              </button>
            ) : (
              <div className="stage-stop__button">{content}</div>
            )}
          </li>
        );
      })}
    </ol>
  );
}
