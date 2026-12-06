import { useEffect, useRef, type ReactNode } from 'react';
import { ArrowRight, CalendarDays, Check, ChevronDown, Heart, Moon, ShieldCheck, Sparkles, Sun, TrendingUp } from 'lucide-react';
import './landing.css';

type Props = { brand: ReactNode; onRegister: () => void; onLogin: () => void; onAdmin: () => void; onPrivacy: () => void; onDashboard?: () => void };

export default function Landing({ brand, onRegister, onLogin, onAdmin, onPrivacy, onDashboard }: Props) {
  const root = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const container = root.current;
    if (!container || !('IntersectionObserver' in window)) return;
    const preference = window.matchMedia('(prefers-reduced-motion: reduce)');
    let observer: IntersectionObserver | undefined;
    const elements = Array.from(container.querySelectorAll<HTMLElement>('.landing-hero-copy, .landing-art, .landing-benefit-strip > span, .landing-section-heading, .landing-steps article, .feature-intro, .feature-details article, .faq-list details, .landing-cta'));
    const reveal = (element: HTMLElement) => { element.classList.remove('reveal-pending'); element.classList.add('revealed'); observer?.unobserve(element); };
    const setup = () => {
      observer?.disconnect();
      elements.forEach(element => element.classList.remove('reveal-pending'));
      if (preference.matches) return;
      observer = new IntersectionObserver(entries => {
        entries.forEach(entry => { if (entry.isIntersecting) reveal(entry.target as HTMLElement); });
      }, { threshold: 0.08, rootMargin: '0px 0px -24px 0px' });
      elements.forEach((element, index) => {
        element.dataset.reveal = element.matches('.landing-art, .feature-details article') ? 'right' : 'left';
        element.style.setProperty('--reveal-delay', `${element.matches('.landing-steps article, .landing-benefit-strip > span') ? (index % 3) * 90 : 0}ms`);
        // Content is visible by default; only enhance items below the viewport.
        if (element.getBoundingClientRect().top >= window.innerHeight - 24 && !element.classList.contains('revealed')) {
          element.classList.add('reveal-pending'); observer?.observe(element);
        }
      });
    };
    const focusReveal = (event: FocusEvent) => {
      const element = (event.target as HTMLElement).closest<HTMLElement>('.reveal-pending');
      if (element) reveal(element);
    };
    setup(); preference.addEventListener('change', setup); container.addEventListener('focusin', focusReveal);
    return () => { observer?.disconnect(); preference.removeEventListener('change', setup); container.removeEventListener('focusin', focusReveal); elements.forEach(element => element.classList.remove('reveal-pending')); };
  }, []);
  return <div className="landing" id="home" ref={root}>
    <a className="skip-link" href="#welcome">Skip to content</a>
    <header className="landing-header">
      <a className="home-brand" href="#home" aria-label="Smart Sleep Sentinel home">{brand}</a>
      <nav aria-label="Main navigation"><a href="#how-it-works">How it works</a><a href="#features">Why Sentinel</a><a href="#questions">FAQs</a></nav>
      <div className="landing-header-actions">{onDashboard ? <button className="primary-btn dashboard-return" onClick={onDashboard}>Dashboard <ArrowRight size={15}/></button> : <><button className="landing-login" onClick={onLogin}>Log In</button><button className="primary-btn" onClick={onRegister}>Create account <ArrowRight size={15}/></button></>}</div>
    </header>

    <main className="landing-main" id="welcome">
      <section className="landing-hero" aria-labelledby="welcome-title">
        <div className="landing-hero-copy">
          <span className="landing-eyebrow"><span/> A LITTLE AWARENESS. A MORE RESTED YOU.</span>
          <h1 id="welcome-title">Good nights.<br/>Brighter <span>tomorrows.</span></h1>
          <p>Get to know your sleep, one night at a time. A thoughtful space to track your rest, understand your patterns, and share your progress.</p>
          <div className="landing-hero-actions"><button className="primary-btn" onClick={onRegister}>{onDashboard ? 'Back to dashboard' : 'Start your sleep journey'} <ArrowRight size={18}/></button><a href="#how-it-works">See how it works <ChevronDown size={16}/></a></div>
          <div className="landing-reassurance"><ShieldCheck size={17}/><span>Your own journal. A clearer picture of your rest.</span></div>
        </div>
        <div className="landing-art" aria-hidden="true">
          <div className="landing-orbit orbit-a"/><div className="landing-orbit orbit-b"/>
          <span className="landing-star star-a">✦</span><span className="landing-star star-b">✧</span><span className="landing-star star-c">✦</span>
          <div className="landing-moon"/>
          <div className="landing-hill back-hill"/><div className="landing-hill front-hill"/>
          <div className="rest-note"><span><Moon size={20}/></span><div>A softer end to your day.<small>A fresh start to tomorrow.</small></div></div>
          <div className="journal-preview"><div className="preview-header"><span><Sun size={17}/> YOUR MORNING CHECK-IN</span><span>✦</span></div><h2>How did you sleep?</h2><p>Take a moment. Make it yours.</p><div className="preview-moods"><span>☁<small>Restless</small></span><span>☾<small>Okay</small></span><span className="chosen"><Sun size={26}/><small>Rested</small></span></div><div className="preview-line"><Check size={14}/> One small habit. A little more insight.</div></div>
          <span className="art-caption">A glimpse of your daily check-in</span>
        </div>
      </section>

      <div className="landing-benefit-strip"><span><Moon size={19}/> A simple daily sleep journal</span><span><TrendingUp size={19}/> Patterns you can see</span><span><Heart size={19}/> Progress you can share</span></div>

      <section className="landing-section" id="how-it-works" aria-labelledby="steps-title">
        <div className="landing-section-heading"><span className="landing-eyebrow">SMALL STEPS, NIGHT AFTER NIGHT</span><h2 id="steps-title">Understanding your sleep<br/>starts with a simple check-in.</h2><p>No complicated routine. Just a little time for yourself.</p></div>
        <div className="landing-steps">{[
          { number: '01', icon: <Heart/>, title: 'Make yourself at home', text: 'Create your account and give your nights a place to land. Your personal journal starts with you.' },
          { number: '02', icon: <Moon/>, title: 'Reflect on your night', text: 'Log when you slept, how rested you feel, and the little things that might have shaped your night.' },
          { number: '03', icon: <TrendingUp/>, title: 'See the bigger picture', text: 'Explore your sleep over time and share daily, two-week, or monthly reports with your Super Admin.' },
        ].map(step => <article key={step.number}><div className="landing-step-top"><span>{step.icon}</span><small>{step.number}</small></div><h3>{step.title}</h3><p>{step.text}</p></article>)}</div>
      </section>

      <section className="landing-features" id="features" aria-labelledby="features-title">
        <div className="feature-intro"><span className="landing-eyebrow">A SPACE THAT GROWS WITH YOU</span><h2 id="features-title">Your nights, connected.<br/>Your patterns, clearer.</h2><p>Bring everyday observations together in one calm, organized space. A late coffee, an early bedtime, a restful morning—there’s room for the whole story.</p><button className="text-btn" onClick={onRegister}>Make space for your sleep <ArrowRight size={17}/></button></div>
        <div className="feature-details"><article><span><CalendarDays/></span><div><h3>A journal that fits your day</h3><p>Record sleep times, quality, naps, and notes. Come back and edit an entry whenever you need.</p></div></article><article><span><TrendingUp/></span><div><h3>See more than a single night</h3><p>Switch between daily, 14-day, and monthly views to explore duration, quality, and bedtime trends.</p></div></article><article><span><ShieldCheck/></span><div><h3>Keep your care team in the picture</h3><p>Your Super Admin can review your sleep records and the report snapshots you submit.</p></div></article></div>
      </section>

      <section className="landing-section landing-faq" id="questions" aria-labelledby="faq-title"><div className="landing-section-heading"><span className="landing-eyebrow">A FEW THINGS YOU MIGHT WONDER</span><h2 id="faq-title">Let’s make it simple.</h2></div><div className="faq-list"><details><summary>What do I need to get started?<ChevronDown size={18}/></summary><p>Just an account and a moment to reflect on your night. You can log your sleep times and how you feel without a wearable device.</p></details><details><summary>Who can see my sleep information?<ChevronDown size={18}/></summary><p>You can view your own entries and reports. The authorized Super Admin and care staff assigned to you can view your sleep records and review submitted reports. Other users cannot access your records.</p></details><details><summary>Does Smart Sleep Sentinel diagnose sleep conditions?<ChevronDown size={18}/></summary><p>No. This platform helps you keep a sleep journal and share observations. It does not provide a diagnosis or replace advice from a qualified healthcare professional.</p></details><details><summary>How do I access the Super Admin dashboard?<ChevronDown size={18}/></summary><p>Use Super Admin access with an administrator account created for your workspace. Public registration creates a user account.</p><button className="text-btn" onClick={onAdmin}>Super Admin access <ArrowRight size={15}/></button></details></div></section>

      <section className="landing-cta"><div><span className="landing-eyebrow"><Sparkles size={15}/> A FRESH START FOR YOUR REST</span><h2>Your next chapter<br/>starts with tonight.</h2><p>A small check-in today. A little more understanding tomorrow.</p></div><button className="primary-btn" onClick={onRegister}>{onDashboard ? 'Go to your dashboard' : 'Create your account'} <ArrowRight size={18}/></button><Moon className="cta-moon" size={165} aria-hidden="true"/></section>
    </main>

    <footer className="landing-footer"><div>{brand}<p>A little awareness today. A better-rested tomorrow.</p></div><div><button onClick={onPrivacy}>Privacy notice</button><button onClick={onAdmin}><ShieldCheck size={14}/> Super Admin access</button><span>© {new Date().getFullYear()} Smart Sleep Sentinel</span></div></footer>
  </div>;
}
