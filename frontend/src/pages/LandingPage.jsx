import Page from '../components/layout/Page';
import AsyncContent from '../components/ui/AsyncContent';
import ChecksSection from '../components/landing/ChecksSection';
import CtaBand from '../components/landing/CtaBand';
import FailedBuildSection from '../components/landing/FailedBuildSection';
import FaqSection from '../components/landing/FaqSection';
import HeroSection from '../components/landing/HeroSection';
import HowItWorksSection from '../components/landing/HowItWorksSection';
import SiteFooter from '../components/landing/SiteFooter';
import useApi from '../hooks/useApi';
import { api } from '../services/api';

export default function LandingPage() {
  const state = useApi(api.getLandingContent);

  return (
    <Page className="landing">
      <AsyncContent state={state}>
        {(content) => (
          <>
            <HeroSection hero={content.hero} pipeline={content.pipeline} />
            <HowItWorksSection id="how-it-works" {...content.howItWorks} />
            <ChecksSection id="checks" {...content.checks} />
            <FailedBuildSection id="failed-builds" {...content.failedBuild} />
            <FaqSection id="faq" {...content.faq} />
            <CtaBand {...content.cta} />
            <SiteFooter />
          </>
        )}
      </AsyncContent>
    </Page>
  );
}
