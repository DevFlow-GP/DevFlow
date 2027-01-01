import { useCallback, useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import JobHeader from '../components/job/JobHeader';
import LogsPanel from '../components/job/LogsPanel';
import StageProgress from '../components/job/StageProgress';
import Page from '../components/layout/Page';
import Alert from '../components/ui/Alert';
import AsyncContent from '../components/ui/AsyncContent';
import useApi from '../hooks/useApi';
import usePolling from '../hooks/usePolling';
import { projectRoute } from '../config/navigation';
import { api } from '../services/api';
import { parseJenkinsLog, stageStates, withPendingStages } from '../utils/jenkinsLog';
import { isBuildActive } from '../utils/status';

const POLL_MS = 2500;
const WHOLE_LOG = 'all';

function BuildView({ project, number }) {
  const navigate = useNavigate();
  const [rerunning, setRerunning] = useState(false);
  const [rerunError, setRerunError] = useState(null);

  // Build and log are fetched together so the status and the log stay in step.
  const fetchBuild = useCallback(async () => {
    const [build, log] = await Promise.all([api.getBuild(project.id, number), api.getBuildLog(project.id, number)]);
    return { build, log };
  }, [project.id, number]);
  const state = usePolling(fetchBuild, { intervalMs: POLL_MS, shouldPoll: (data) => isBuildActive(data?.build) });

  const parsed = useMemo(() => parseJenkinsLog(state.data?.log ?? ''), [state.data?.log]);

  // Only to draw the stages still ahead; without it the line shows the ones reached so far.
  const catalog = useApi(api.getPipelineCatalog);

  // null until the user picks: a failed build then opens on the stage that failed.
  const [picked, setPicked] = useState(null);

  const rerun = async () => {
    setRerunning(true);
    setRerunError(null);
    try {
      const { queue_id: queueId } = await api.triggerBuild(project.id);
      // The project page follows the queued build until it gets a number.
      navigate(projectRoute(project.id), { state: { queueId } });
    } catch (err) {
      setRerunError(err.message);
      setRerunning(false);
    }
  };

  return (
    <AsyncContent state={state} loadingLabel={`Loading build #${number}…`}>
      {({ build, log }) => {
        const live = isBuildActive(build);
        const reached = stageStates(parsed.stages, build, parsed.skipped);
        const stages = withPendingStages(reached, build, catalog.data?.stages);
        const failedStage = reached.find((stage) => stage.state === 'failed')?.name ?? null;
        const activeStage = picked === WHOLE_LOG ? null : (picked ?? failedStage);
        return (
          <>
            <JobHeader project={project} build={build} onRerun={rerun} rerunning={rerunning} />
            <div className="job-body">
              {rerunError && (
                <Alert tone="error" icon="error" title="Couldn't start a build">
                  {rerunError}
                </Alert>
              )}
              <StageProgress
                stages={stages}
                live={live}
                selected={activeStage}
                onSelect={(name) => setPicked(name === activeStage ? WHOLE_LOG : name)}
              />
              <LogsPanel
                lines={parsed.lines}
                activeStage={activeStage}
                failedStage={failedStage}
                onShowAll={() => setPicked(WHOLE_LOG)}
                rawText={log}
                fileName={`${project.name}-build-${build.number}.log`}
                live={live}
              />
            </div>
          </>
        );
      }}
    </AsyncContent>
  );
}

export default function BuildPage() {
  const { projectId, number } = useParams();
  const fetchProject = useCallback(() => api.getProject(projectId), [projectId]);
  const project = useApi(fetchProject);

  return (
    <Page variant="plain">
      <AsyncContent state={project} loadingLabel="Loading project…">
        {(data) => <BuildView project={data} number={Number(number)} />}
      </AsyncContent>
    </Page>
  );
}
