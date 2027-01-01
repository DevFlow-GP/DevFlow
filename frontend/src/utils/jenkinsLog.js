/**
 * Turns Jenkins console text into lines and stages for the build page.
 *
 * Jenkins' plain-text log has no timestamps or stage data, so stages are read from
 * the Pipeline markers it prints: "[Pipeline] { (Checkout)" opens a stage,
 * "[Pipeline] // stage" closes it. A stage the pipeline skipped (e.g. Test in a
 * repo without tests) prints "[DevFlow] Stage skipped: <reason>" inside it; see
 * devflow_stage in the JTE repo. This is a stopgap until the backend exposes
 * stages properly (the stage statuses devflow_stage will report to DevFlow).
 */

const STAGE_START = /^\[Pipeline\] \{ \((.+)\)$/;
const STAGE_END = /^\[Pipeline\] \/\/ stage$/;
const STAGE_SKIPPED = /^\[DevFlow\] Stage skipped: (.*)$/;
/** Lines outside any stage, e.g. Jenkins' closing "ERROR: ..." and "Finished: ...". */
export const NO_STAGE = 'Setup';

function toneOf(text) {
  if (/^Finished: SUCCESS/.test(text)) return 'final';
  if (/^Finished: /.test(text) || /\b(ERROR|FATAL|Exception)\b|error:/i.test(text)) return 'error';
  if (/\bWARN(ING)?\b/.test(text) || STAGE_SKIPPED.test(text)) return 'warning';
  if (text.startsWith('[Pipeline]') || text.startsWith('+ ')) return 'muted';
  return 'default';
}

/**
 * { lines: [{ number, stage, tone, text }], stages: ['Checkout', 'Build', ...],
 *   skipped: { [stage]: reason } }
 */
export function parseJenkinsLog(text) {
  const lines = [];
  const stages = [];
  const skipped = {};
  const rawLines = text.split(/\r?\n/);
  let current = NO_STAGE;
  rawLines.forEach((raw, index) => {
    const start = raw.match(STAGE_START);
    if (start) {
      current = start[1];
      if (!stages.includes(current)) stages.push(current);
    }
    const skip = raw.match(STAGE_SKIPPED);
    if (skip && current !== NO_STAGE) skipped[current] = skip[1];
    if (raw === '' && index === rawLines.length - 1) return; // trailing newline
    lines.push({ number: index + 1, stage: current, tone: toneOf(raw), text: raw });
    if (STAGE_END.test(raw)) current = NO_STAGE;
  });
  return { lines, stages, skipped };
}

/**
 * Stage cards for StageProgress: each stage is done, skipped, running, failed or
 * aborted, judged from which stages the log reached, the skip markers, and how
 * the build ended. A failure in the last stage wins over its skip marker.
 */
export function stageStates(stages, build, skipped = {}) {
  return stages.map((name, index) => {
    const last = index === stages.length - 1;
    let state = name in skipped ? 'skipped' : 'done';
    if (last && build.status === 'running') state = state === 'skipped' ? 'skipped' : 'running';
    else if (last && build.status !== 'success') state = build.status === 'aborted' ? 'aborted' : 'failed';
    return { name, state, reason: skipped[name] ?? null };
  });
}

/**
 * Adds the template's stages the build hasn't reached, as 'pending', so the whole
 * pipeline shows from the start. `allStages` is the catalog's stage list or null.
 * Left alone when the build finished fine, or ran stages the template doesn't have
 * (a delete build, or a build from before the template changed).
 */
export function withPendingStages(reached, build, allStages) {
  if (!allStages || build.action === 'delete' || build.status === 'success') return reached;
  const names = reached.map((stage) => stage.name);
  if (names.some((name) => !allStages.includes(name))) return reached;
  const pending = allStages.filter((name) => !names.includes(name));
  return [...reached, ...pending.map((name) => ({ name, state: 'pending', reason: null }))];
}
