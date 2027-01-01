import Button from '../ui/Button';
import PipelineLine from './PipelineLine';
import { ROUTES } from '../../config/navigation';

export default function HeroSection({ hero, pipeline }) {
  return (
    <section className="hero">
      <div className="landing__inner">
        <h1 className="hero__title">{hero.title}</h1>
        <p className="hero__subtitle">{hero.subtitle}</p>
        <div className="hero__actions">
          <Button size="lg" to={ROUTES.githubIntegration}>
            {hero.primaryCta}
          </Button>
          <a href="#failed-builds" className="hero__more">
            {hero.secondaryCta}
          </a>
        </div>
        <PipelineLine {...pipeline} />
      </div>
    </section>
  );
}
