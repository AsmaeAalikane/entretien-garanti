import React from 'react';
import { useApp } from '../context/AppContext';
import Navbar from '../components/Navbar';
import { 
  Sparkles, 
  ArrowRight, 
  ShieldCheck, 
  Eye, 
  FileSearch, 
  Target, 
  FileEdit, 
  BarChart3 
} from 'lucide-react';

const homeTranslations = {
  en: {
    heroBadge: "Transparent AI powered job search",
    heroTitle: "Your next interview starts here.",
    heroDesc: "Optimize your job search with artificial intelligence. Analyze your resume, discover the best opportunities, and craft tailored applications with method and confidence.",
    startFree: "Get started for free",
    explorePlatform: "Explore the platform",
    controlBadge: "You stay in control",
    matchingBadge: "Explainable matching",
    featuresPill: "Structured Job Search",
    featuresTitle: "Everything you need to apply with clarity.",
    feature1Title: "Smart Resume Analysis",
    feature1Desc: "Extract your details and review every piece of information before saving.",
    feature2Title: "Offer Matching",
    feature2Desc: "Understand your profile strengths and identify skills to develop.",
    feature3Title: "Tailored Documents",
    feature3Desc: "Prepare a customized CV and a cover letter to review before applying.",
    feature4Title: "Application Tracking",
    feature4Desc: "Keep a crystal-clear overview of all your applications and statuses.",
    howItWorksPill: "Simple, yet controlled",
    howItWorksTitle: "Your journey in four steps.",
    step1Title: "Create your account",
    step1Desc: "Centralize your preferences and career goals.",
    step2Title: "Upload your resume",
    step2Desc: "The AI provides a structured profile, ready for your validation.",
    step3Title: "Explore opportunities",
    step3Desc: "Compare matched openings tailored to your skill set.",
    step4Title: "Prepare and follow up",
    step4Desc: "Review your documents and manage your application pipeline.",
    footerProject: "entretien-garanti",
    footerGithub: "GitHub — entretien-garanti",
    footerCopyright: "© 2026 Data science project"
  },
  fr: {
    heroBadge: "IA transparente au service de votre recherche",
    heroTitle: "Votre prochain entretien commence ici.",
    heroDesc: "Optimisez votre recherche d'emploi grâce à l'intelligence artificielle. Analysez votre CV, trouvez les meilleures opportunités et préparez vos candidatures avec méthode.",
    startFree: "Commencer gratuitement",
    explorePlatform: "Découvrir la plateforme",
    controlBadge: "Vous gardez le contrôle",
    matchingBadge: "Matching explicable",
    featuresPill: "Une recherche plus structurée",
    featuresTitle: "Tout ce qu'il faut pour candidater avec clarté.",
    feature1Title: "Analyse intelligente du CV",
    feature1Desc: "Extrayez vos informations et vérifiez chaque détail avant de l'enregistrer.",
    feature2Title: "Matching avec les offres",
    feature2Desc: "Comprenez les forces de votre profil et les compétences à développer.",
    feature3Title: "Documents personnalisés",
    feature3Desc: "Préparez un CV adapté et une lettre à relire avant toute utilisation.",
    feature4Title: "Suivi des candidatures",
    feature4Desc: "Gardez une vision nette de vos démarches et de leurs évolutions.",
    howItWorksPill: "Simple, mais contrôlé",
    howItWorksTitle: "Votre parcours en quatre étapes.",
    step1Title: "Créez votre compte",
    step1Desc: "Centralisez vos préférences et objectifs.",
    step2Title: "Importez votre CV",
    step2Desc: "L'IA propose une lecture structurée, à valider.",
    step3Title: "Explorez les offres",
    step3Desc: "Comparez les opportunités à votre profil.",
    step4Title: "Préparez et suivez",
    step4Desc: "Relisez vos documents et pilotez vos candidatures.",
    footerProject: "entretien-garanti",
    footerGithub: "GitHub — entretien-garanti",
    footerCopyright: "© 2026 Data science project"
  }
};

export default function HomePage() {
  const { navigateTo, language } = useApp();
  const t = homeTranslations[language] || homeTranslations.en;

  return (
    <div className="min-h-screen bg-white flex flex-col">
      <Navbar />

      {/* HERO SECTION */}
      <section className="pt-12 pb-20 px-6 max-w-7xl mx-auto w-full">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 items-center">
          
          {/* Left Hero Text */}
          <div className="lg:col-span-7 space-y-6">
            <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-[#EAF0FF] border border-[#D8D4FD] text-[#6655F5] text-xs font-semibold">
              <Sparkles className="w-3.5 h-3.5" />
              <span>{t.heroBadge}</span>
            </div>

            <h1 className="text-4xl sm:text-5xl lg:text-[54px] font-extrabold text-[#142746] leading-[1.15] tracking-tight">
              {t.heroTitle}
            </h1>

            <p className="text-lg text-[#657895] leading-relaxed max-w-2xl">
              {t.heroDesc}
            </p>

            {/* CTAs */}
            <div className="flex flex-wrap items-center gap-4 pt-2">
              <button
                onClick={() => navigateTo('signup')}
                className="bg-[#142F59] hover:bg-[#19365F] text-white px-7 py-3.5 rounded-xl font-semibold text-base transition-all shadow-md hover:shadow-lg flex items-center gap-2 group"
              >
                <span>{t.startFree}</span>
                <ArrowRight className="w-4 h-4 transition-transform group-hover:translate-x-1" />
              </button>

              <button
                onClick={() => {
                  const el = document.getElementById('features');
                  if (el) el.scrollIntoView({ behavior: 'smooth' });
                }}
                className="bg-white hover:bg-gray-50 border border-[#D8E2F0] text-[#142746] px-6 py-3.5 rounded-xl font-semibold text-base transition shadow-sm"
              >
                {t.explorePlatform}
              </button>
            </div>

            {/* Mini Trust Badges */}
            <div className="flex flex-wrap items-center gap-6 pt-4 text-sm text-[#657895]">
              <div className="flex items-center gap-2 font-medium">
                <ShieldCheck className="w-4 h-4 text-[#6655F5]" />
                <span>{t.controlBadge}</span>
              </div>
              <div className="flex items-center gap-2 font-medium">
                <Eye className="w-4 h-4 text-[#6655F5]" />
                <span>{t.matchingBadge}</span>
              </div>
            </div>
          </div>

          {/* Right Hero Image / Mockup Card */}
          <div className="lg:col-span-5 flex justify-center">
            <div className="relative w-full max-w-lg rounded-2xl bg-white p-3 shadow-xl border border-[#D8E2F0]/80 overflow-hidden">
              <img 
                src="/assets/hero_illustration.png" 
                alt="Plateforme Entretien Garanti" 
                className="w-full h-auto rounded-xl object-contain"
                onError={(e) => {
                  e.target.onerror = null;
                  e.target.src = "https://images.unsplash.com/photo-1551836022-d5d88e9218df?w=600&auto=format&fit=crop&q=80";
                }}
              />
            </div>
          </div>

        </div>
      </section>

      {/* FEATURES SECTION */}
      <section id="features" className="py-20 px-6 max-w-7xl mx-auto w-full border-t border-[#F0F4FA]">
        <div className="text-center max-w-2xl mx-auto mb-16">
          <p className="text-xs font-bold uppercase tracking-wider text-[#6655F5] mb-2">
            {t.featuresPill}
          </p>
          <h2 className="text-3xl font-extrabold text-[#142746]">
            {t.featuresTitle}
          </h2>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
          {/* Card 1 */}
          <div className="bg-white rounded-2xl p-7 border border-[#D8E2F0] shadow-sm hover:shadow-md transition">
            <div className="w-12 h-12 rounded-xl bg-[#EAF0FF] flex items-center justify-center text-[#6655F5] mb-5">
              <FileSearch className="w-6 h-6" />
            </div>
            <h3 className="text-lg font-bold text-[#142746] mb-2">
              {t.feature1Title}
            </h3>
            <p className="text-sm text-[#657895] leading-relaxed">
              {t.feature1Desc}
            </p>
          </div>

          {/* Card 2 */}
          <div className="bg-white rounded-2xl p-7 border border-[#D8E2F0] shadow-sm hover:shadow-md transition">
            <div className="w-12 h-12 rounded-xl bg-[#EAF0FF] flex items-center justify-center text-[#6655F5] mb-5">
              <Target className="w-6 h-6" />
            </div>
            <h3 className="text-lg font-bold text-[#142746] mb-2">
              {t.feature2Title}
            </h3>
            <p className="text-sm text-[#657895] leading-relaxed">
              {t.feature2Desc}
            </p>
          </div>

          {/* Card 3 */}
          <div className="bg-white rounded-2xl p-7 border border-[#D8E2F0] shadow-sm hover:shadow-md transition">
            <div className="w-12 h-12 rounded-xl bg-[#EAF0FF] flex items-center justify-center text-[#6655F5] mb-5">
              <FileEdit className="w-6 h-6" />
            </div>
            <h3 className="text-lg font-bold text-[#142746] mb-2">
              {t.feature3Title}
            </h3>
            <p className="text-sm text-[#657895] leading-relaxed">
              {t.feature3Desc}
            </p>
          </div>

          {/* Card 4 */}
          <div className="bg-white rounded-2xl p-7 border border-[#D8E2F0] shadow-sm hover:shadow-md transition">
            <div className="w-12 h-12 rounded-xl bg-[#EAF0FF] flex items-center justify-center text-[#6655F5] mb-5">
              <BarChart3 className="w-6 h-6" />
            </div>
            <h3 className="text-lg font-bold text-[#142746] mb-2">
              {t.feature4Title}
            </h3>
            <p className="text-sm text-[#657895] leading-relaxed">
              {t.feature4Desc}
            </p>
          </div>
        </div>
      </section>

      {/* HOW IT WORKS SECTION */}
      <section id="how-it-works" className="py-20 px-6 max-w-7xl mx-auto w-full border-t border-[#F0F4FA]">
        <div className="text-center max-w-2xl mx-auto mb-16">
          <p className="text-xs font-bold uppercase tracking-wider text-[#6655F5] mb-2">
            {t.howItWorksPill}
          </p>
          <h2 className="text-3xl font-extrabold text-[#142746]">
            {t.howItWorksTitle}
          </h2>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
          {/* Step 01 */}
          <div className="bg-white rounded-2xl p-7 border border-[#D8E2F0] shadow-sm hover:shadow-md transition">
            <span className="text-3xl font-extrabold text-[#6655F5] block mb-4">01</span>
            <h3 className="text-lg font-bold text-[#142746] mb-2">{t.step1Title}</h3>
            <p className="text-sm text-[#657895] leading-relaxed">
              {t.step1Desc}
            </p>
          </div>

          {/* Step 02 */}
          <div className="bg-white rounded-2xl p-7 border border-[#D8E2F0] shadow-sm hover:shadow-md transition">
            <span className="text-3xl font-extrabold text-[#6655F5] block mb-4">02</span>
            <h3 className="text-lg font-bold text-[#142746] mb-2">{t.step2Title}</h3>
            <p className="text-sm text-[#657895] leading-relaxed">
              {t.step2Desc}
            </p>
          </div>

          {/* Step 03 */}
          <div className="bg-white rounded-2xl p-7 border border-[#D8E2F0] shadow-sm hover:shadow-md transition">
            <span className="text-3xl font-extrabold text-[#6655F5] block mb-4">03</span>
            <h3 className="text-lg font-bold text-[#142746] mb-2">{t.step3Title}</h3>
            <p className="text-sm text-[#657895] leading-relaxed">
              {t.step3Desc}
            </p>
          </div>

          {/* Step 04 */}
          <div className="bg-white rounded-2xl p-7 border border-[#D8E2F0] shadow-sm hover:shadow-md transition">
            <span className="text-3xl font-extrabold text-[#6655F5] block mb-4">04</span>
            <h3 className="text-lg font-bold text-[#142746] mb-2">{t.step4Title}</h3>
            <p className="text-sm text-[#657895] leading-relaxed">
              {t.step4Desc}
            </p>
          </div>
        </div>
      </section>

      {/* FOOTER */}
      <footer className="bg-white border-t border-[#D8E2F0] py-6 px-6 mt-auto">
        <div className="max-w-7xl mx-auto flex items-center justify-between text-xs text-[#657895]">
          <span className="font-semibold text-[#142746]">{t.footerProject}</span>
          <a
            href="https://github.com/AsmaeAalikane/entretien-garanti"
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1.5 hover:text-[#142746] transition font-medium"
          >
            <svg className="w-4 h-4" viewBox="0 0 24 24" fill="currentColor">
              <path d="M12 2C6.477 2 2 6.477 2 12c0 4.418 2.865 8.166 6.839 9.489.5.092.682-.217.682-.482 0-.237-.009-.868-.013-1.703-2.782.604-3.369-1.341-3.369-1.341-.454-1.154-1.11-1.462-1.11-1.462-.908-.62.069-.608.069-.608 1.003.07 1.531 1.03 1.531 1.03.892 1.529 2.341 1.087 2.91.831.092-.646.35-1.086.636-1.336-2.22-.253-4.555-1.11-4.555-4.943 0-1.091.39-1.984 1.029-2.683-.103-.253-.446-1.27.098-2.647 0 0 .84-.269 2.75 1.025A9.578 9.578 0 0 1 12 6.836c.85.004 1.705.115 2.504.337 1.909-1.294 2.747-1.025 2.747-1.025.546 1.377.202 2.394.1 2.647.64.699 1.028 1.592 1.028 2.683 0 3.842-2.339 4.687-4.566 4.935.359.309.678.919.678 1.852 0 1.336-.012 2.415-.012 2.743 0 .267.18.578.688.48C19.138 20.163 22 16.418 22 12c0-5.523-4.477-10-10-10z"/>
            </svg>
            {t.footerGithub}
          </a>
          <span>{t.footerCopyright}</span>
        </div>
      </footer>

    </div>
  );
}
