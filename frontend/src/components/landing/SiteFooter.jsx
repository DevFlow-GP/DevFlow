import { Link } from 'react-router-dom';
import Logo from '../ui/Logo';
import { LANDING_SECTIONS, ROUTES } from '../../config/navigation';

export default function SiteFooter() {
  return (
    <footer className="site-footer">
      <div className="landing__inner site-footer__inner">
        <Logo />
        <nav className="site-footer__links" aria-label="Footer">
          {LANDING_SECTIONS.map((section) => (
            <Link key={section.id} to={`${ROUTES.landing}#${section.id}`}>
              {section.label}
            </Link>
          ))}
          <Link to={ROUTES.signUp}>Create an account</Link>
        </nav>
      </div>
    </footer>
  );
}
