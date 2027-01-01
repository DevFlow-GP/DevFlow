import Alert from '../ui/Alert';
import Card from '../ui/Card';
import EmptyState from '../ui/EmptyState';
import StatusBadge from '../ui/StatusBadge';
import LiveUrl from '../ui/LiveUrl';
import { formatRelative } from '../../utils/formatDate';
import { deploymentStatusKey } from '../../utils/status';

/** Where the project's app runs, from `project.deployment` (null until a build deploys it). */
export default function DeploymentCard({ deployment }) {
  if (!deployment) {
    return (
      <Card padding="lg">
        <EmptyState
          icon="rocket_launch"
          title="Not deployed yet"
          description="The app's public address appears here after a successful build. Traffic, resources and replicas are coming soon."
        />
      </Card>
    );
  }

  return (
    <div className="card card--clip">
      <div className="card__header">
        <h3 className="panel-title panel-title--flush">Deployment</h3>
        <StatusBadge status={deploymentStatusKey(deployment)} />
      </div>
      <div className="card__body stack">
        {deployment.url ? (
          <div>
            <LiveUrl url={deployment.url} />
            <div className="project-meta">Deployed {formatRelative(deployment.deployed_at)}</div>
          </div>
        ) : (
          <p className="text-muted">The app has never started. The log of the last build shows why.</p>
        )}
        {deployment.url && deployment.last_deploy_failed && (
          <Alert tone="warning" icon="warning" title="The last deploy failed">
            The address still shows the previous version.
          </Alert>
        )}
        <div className="project-meta">Traffic, resources and replicas: coming soon</div>
      </div>
    </div>
  );
}
