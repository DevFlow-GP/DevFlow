import Card from '../ui/Card';
import Icon from '../ui/Icon';
import StageFlow from '../ui/StageFlow';
import cx from '../../utils/classNames';

const STATE_DISPLAY = {
  done: { icon: 'check_circle', label: 'Done' },
  skipped: { icon: 'skip_next', label: 'Skipped' },
  running: { icon: 'progress_activity', label: 'Running' },
  failed: { icon: 'cancel', label: 'Failed here' },
  aborted: { icon: 'block', label: 'Aborted here' },
};

function StageCard({ name, state, reason }) {
  const display = STATE_DISPLAY[state];
  return (
    <div className={cx('stage-card', `stage-card--${state}`)} title={reason ?? undefined}>
      <div>
        <div className="stage-card__name">{name}</div>
        <div className="stage-card__meta">{display.label}</div>
      </div>
      <Icon name={display.icon} size="sm" />
    </div>
  );
}

/** stages: [{ name, state: done | skipped | running | failed | aborted, reason }] */
export default function StageProgress({ stages }) {
  const done = stages.filter((stage) => stage.state === 'done').length;
  const skipped = stages.filter((stage) => stage.state === 'skipped');
  let summary = 'No stages reported yet';
  if (stages.length) {
    summary = `${done} / ${stages.length} stages completed`;
    if (skipped.length) summary += ` · ${skipped.length} skipped`;
  }
  return (
    <Card shadow>
      <div className="stage-progress__head">
        <span className="eyebrow text-muted">Pipeline Stage Progression</span>
        <span className="stage-progress__summary">{summary}</span>
      </div>
      {stages.length > 0 && (
        <div className="stage-cards">
          <StageFlow items={stages} getKey={(stage) => stage.name} renderItem={(stage) => <StageCard {...stage} />} />
        </div>
      )}
      {skipped.map((stage) => (
        <div key={stage.name} className="notice stage-progress__skip">
          <Icon name="skip_next" size="sm" />
          <span>
            <strong>{stage.name}</strong> was skipped: {stage.reason}.
          </span>
        </div>
      ))}
    </Card>
  );
}
