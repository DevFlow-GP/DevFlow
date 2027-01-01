import Button from '../ui/Button';
import { ROUTES } from '../../config/navigation';

export default function CtaBand({ title, description, button }) {
  return (
    <section className="cta-band">
      <div className="landing__inner cta-band__inner">
        <div>
          <h2 className="cta-band__title">{title}</h2>
          <p className="cta-band__text">{description}</p>
        </div>
        <Button size="lg" to={ROUTES.githubIntegration}>
          {button}
        </Button>
      </div>
    </section>
  );
}
