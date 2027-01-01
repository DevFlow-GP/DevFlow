import Icon from '../ui/Icon';
import StageLine from '../ui/StageLine';

function summarize(stages, live) {
  const stopped = stages.find((stage) => stage.state === 'failed' || stage.state === 'aborted');
  if (stopped) return stopped.state === 'failed' ? `Failed at ${stopped.name}` : `Aborted at ${stopped.name}`;
  const running = stages.find((stage) => stage.state === 'running');
  if (running) return `Running ${running.name}`;
  if (live) return 'Starting the build';
  if (!stages.some((stage) => stage.state !== 'pending')) return 'The build ended before its first stage';
  const skipped = stages.filter((stage) => stage.state === 'skipped').length;
  return skipped ? `Finished, ${skipped} of ${stages.length} stages skipped` : 'Every stage finished';
}

/** The build as a line; selecting a stage shows only its part of the log. */
export default function StageProgress({ stages, live, selected, onSelect }) {
  return (
    <section className="stage-progress" aria-label="Build stages">
      <p className="stage-progress__summary" role="status">
        {summarize(stages, live)}
      </p>
      <StageLine
        stages={stages}
        pendingLabel={live ? 'Waiting' : 'Not reached'}
        selected={selected}
        onSelect={onSelect}
      />
      {stages
        .filter((stage) => stage.state === 'skipped')
        .map((stage) => (
          <div key={stage.name} className="notice stage-progress__skip">
            <Icon name="skip_next" size="sm" />
            <span>
              <strong>{stage.name}</strong> was skipped: {stage.reason}.
            </span>
          </div>
        ))}
    </section>
  );
}
