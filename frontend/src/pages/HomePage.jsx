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
  BarChart3, 
  CheckCircle2 
} from 'lucide-react';

export default function HomePage() {
  const { navigateTo } = useApp();

  return (
    <div className="min-h-screen bg-[#F6F8FC] flex flex-col">
      <Navbar />

      {/* HERO SECTION */}
      <section className="pt-12 pb-20 px-6 max-w-7xl mx-auto w-full">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 items-center">
          
          {/* Left Hero Text */}
          <div className="lg:col-span-7 space-y-6">
            <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-[#EAF0FF] border border-[#D8D4FD] text-[#6655F5] text-xs font-semibold">
              <Sparkles className="w-3.5 h-3.5" />
              <span>IA transparente au service de votre recherche</span>
            </div>

            <h1 className="text-4xl sm:text-5xl lg:text-[54px] font-extrabold text-[#142746] leading-[1.15] tracking-tight">
              Votre prochain entretien commence ici.
            </h1>

            <p className="text-lg text-[#657895] leading-relaxed max-w-2xl">
              Optimisez votre recherche d'emploi grâce à l'intelligence artificielle. Analysez votre CV, trouvez les meilleures opportunités et préparez vos candidatures avec méthode.
            </p>

            {/* CTAs */}
            <div className="flex flex-wrap items-center gap-4 pt-2">
              <button
                onClick={() => navigateTo('signup')}
                className="bg-[#142F59] hover:bg-[#19365F] text-white px-7 py-3.5 rounded-xl font-semibold text-base transition-all shadow-md hover:shadow-lg flex items-center gap-2 group"
              >
                <span>Commencer gratuitement</span>
                <ArrowRight className="w-4 h-4 transition-transform group-hover:translate-x-1" />
              </button>

              <button
                onClick={() => {
                  const el = document.getElementById('features');
                  if (el) el.scrollIntoView({ behavior: 'smooth' });
                }}
                className="bg-white hover:bg-gray-50 border border-[#D8E2F0] text-[#142746] px-6 py-3.5 rounded-xl font-semibold text-base transition shadow-sm"
              >
                Découvrir la plateforme
              </button>
            </div>

            {/* Mini Trust Badges */}
            <div className="flex flex-wrap items-center gap-6 pt-4 text-sm text-[#657895]">
              <div className="flex items-center gap-2 font-medium">
                <ShieldCheck className="w-4 h-4 text-[#6655F5]" />
                <span>Vous gardez le contrôle</span>
              </div>
              <div className="flex items-center gap-2 font-medium">
                <Eye className="w-4 h-4 text-[#6655F5]" />
                <span>Matching explicable</span>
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
      <section id="features" className="py-20 px-6 max-w-7xl mx-auto w-full">
        <div className="text-center max-w-2xl mx-auto mb-16">
          <p className="text-xs font-bold uppercase tracking-wider text-[#6655F5] mb-2">
            Une recherche plus structurée
          </p>
          <h2 className="text-3xl font-extrabold text-[#142746]">
            Tout ce qu'il faut pour candidater avec clarté.
          </h2>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
          {/* Card 1 */}
          <div className="bg-white rounded-2xl p-7 border border-[#D8E2F0] shadow-sm hover:shadow-md transition">
            <div className="w-12 h-12 rounded-xl bg-[#EAF0FF] flex items-center justify-center text-[#6655F5] mb-5">
              <FileSearch className="w-6 h-6" />
            </div>
            <h3 className="text-lg font-bold text-[#142746] mb-2">
              Analyse intelligente du CV
            </h3>
            <p className="text-sm text-[#657895] leading-relaxed">
              Extrayez vos informations et vérifiez chaque détail avant de l'enregistrer.
            </p>
          </div>

          {/* Card 2 */}
          <div className="bg-white rounded-2xl p-7 border border-[#D8E2F0] shadow-sm hover:shadow-md transition">
            <div className="w-12 h-12 rounded-xl bg-[#EAF0FF] flex items-center justify-center text-[#6655F5] mb-5">
              <Target className="w-6 h-6" />
            </div>
            <h3 className="text-lg font-bold text-[#142746] mb-2">
              Matching avec les offres
            </h3>
            <p className="text-sm text-[#657895] leading-relaxed">
              Comprenez les forces de votre profil et les compétences à développer.
            </p>
          </div>

          {/* Card 3 */}
          <div className="bg-white rounded-2xl p-7 border border-[#D8E2F0] shadow-sm hover:shadow-md transition">
            <div className="w-12 h-12 rounded-xl bg-[#EAF0FF] flex items-center justify-center text-[#6655F5] mb-5">
              <FileEdit className="w-6 h-6" />
            </div>
            <h3 className="text-lg font-bold text-[#142746] mb-2">
              Documents personnalisés
            </h3>
            <p className="text-sm text-[#657895] leading-relaxed">
              Préparez un CV adapté et une lettre à relire avant toute utilisation.
            </p>
          </div>

          {/* Card 4 */}
          <div className="bg-white rounded-2xl p-7 border border-[#D8E2F0] shadow-sm hover:shadow-md transition">
            <div className="w-12 h-12 rounded-xl bg-[#EAF0FF] flex items-center justify-center text-[#6655F5] mb-5">
              <BarChart3 className="w-6 h-6" />
            </div>
            <h3 className="text-lg font-bold text-[#142746] mb-2">
              Suivi des candidatures
            </h3>
            <p className="text-sm text-[#657895] leading-relaxed">
              Gardez une vision nette de vos démarches et de leurs évolutions.
            </p>
          </div>
        </div>
      </section>

      {/* HOW IT WORKS SECTION */}
      <section id="how-it-works" className="py-20 px-6 max-w-7xl mx-auto w-full">
        <div className="text-center max-w-2xl mx-auto mb-16">
          <p className="text-xs font-bold uppercase tracking-wider text-[#6655F5] mb-2">
            Simple, mais contrôlé
          </p>
          <h2 className="text-3xl font-extrabold text-[#142746]">
            Votre parcours en quatre étapes.
          </h2>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
          {/* Step 01 */}
          <div className="bg-white rounded-2xl p-7 border border-[#D8E2F0] shadow-sm hover:shadow-md transition">
            <span className="text-3xl font-extrabold text-[#6655F5] block mb-4">01</span>
            <h3 className="text-lg font-bold text-[#142746] mb-2">Créez votre compte</h3>
            <p className="text-sm text-[#657895] leading-relaxed">
              Centralisez vos préférences et objectifs.
            </p>
          </div>

          {/* Step 02 */}
          <div className="bg-white rounded-2xl p-7 border border-[#D8E2F0] shadow-sm hover:shadow-md transition">
            <span className="text-3xl font-extrabold text-[#6655F5] block mb-4">02</span>
            <h3 className="text-lg font-bold text-[#142746] mb-2">Importez votre CV</h3>
            <p className="text-sm text-[#657895] leading-relaxed">
              L'IA propose une lecture structurée, à valider.
            </p>
          </div>

          {/* Step 03 */}
          <div className="bg-white rounded-2xl p-7 border border-[#D8E2F0] shadow-sm hover:shadow-md transition">
            <span className="text-3xl font-extrabold text-[#6655F5] block mb-4">03</span>
            <h3 className="text-lg font-bold text-[#142746] mb-2">Explorez les offres</h3>
            <p className="text-sm text-[#657895] leading-relaxed">
              Comparez les opportunités à votre profil.
            </p>
          </div>

          {/* Step 04 */}
          <div className="bg-white rounded-2xl p-7 border border-[#D8E2F0] shadow-sm hover:shadow-md transition">
            <span className="text-3xl font-extrabold text-[#6655F5] block mb-4">04</span>
            <h3 className="text-lg font-bold text-[#142746] mb-2">Préparez et suivez</h3>
            <p className="text-sm text-[#657895] leading-relaxed">
              Relisez vos documents et pilotez vos candidatures.
            </p>
          </div>
        </div>
      </section>

      {/* PRICING SECTION - Dark Navy background as in screenshot */}
      <section id="pricing" className="bg-[#0E1E38] text-white py-24 px-6 mt-12">
        <div className="max-w-7xl mx-auto">
          
          <div className="text-center max-w-2xl mx-auto mb-16">
            <p className="text-xs font-bold uppercase tracking-wider text-purple-300 mb-2">
              Des formules adaptées à vos besoins
            </p>
            <h2 className="text-3xl md:text-4xl font-extrabold text-white mb-3">
              Choisissez votre rythme.
            </h2>
            <p className="text-sm text-[#8A9EB8]">
              Les modalités détaillées seront précisées dans les spécifications du projet.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-8 max-w-5xl mx-auto">
            
            {/* Card 1: Découverte */}
            <div className="bg-white rounded-2xl p-8 text-[#142746] shadow-xl flex flex-col justify-between">
              <div>
                <h3 className="text-xl font-bold mb-1">Découverte</h3>
                <p className="text-sm text-[#657895] mb-6">Fonctionnalités essentielles</p>
                <div className="border-t border-[#D8E2F0] pt-6">
                  <p className="text-xs text-[#657895]">Détails de l'offre à définir</p>
                </div>
              </div>
              <button
                onClick={() => navigateTo('signup')}
                className="mt-8 w-full py-2.5 px-4 rounded-xl border border-[#D8E2F0] text-sm font-semibold hover:bg-gray-50 transition"
              >
                Sélectionner
              </button>
            </div>

            {/* Card 2: Candidat (Populaire) */}
            <div className="bg-white rounded-2xl p-8 text-[#142746] shadow-xl relative flex flex-col justify-between ring-2 ring-[#6655F5]">
              <span className="absolute -top-3 right-6 bg-[#EAF0FF] text-[#6655F5] border border-[#D8D4FD] text-xs font-bold px-3 py-1 rounded-full">
                Populaire
              </span>
              <div>
                <h3 className="text-xl font-bold mb-1">Candidat</h3>
                <p className="text-sm text-[#657895] mb-6">Accompagnement complet</p>
                <div className="border-t border-[#D8E2F0] pt-6">
                  <p className="text-xs text-[#657895]">Détails de l'offre à définir</p>
                </div>
              </div>
              <button
                onClick={() => navigateTo('signup')}
                className="mt-8 w-full py-2.5 px-4 rounded-xl bg-[#142F59] text-white text-sm font-semibold hover:bg-[#19365F] transition"
              >
                Commencer
              </button>
            </div>

            {/* Card 3: Professionnel */}
            <div className="bg-white rounded-2xl p-8 text-[#142746] shadow-xl flex flex-col justify-between">
              <div>
                <h3 className="text-xl font-bold mb-1">Professionnel</h3>
                <p className="text-sm text-[#657895] mb-6">Pour aller plus loin</p>
                <div className="border-t border-[#D8E2F0] pt-6">
                  <p className="text-xs text-[#657895]">Détails de l'offre à définir</p>
                </div>
              </div>
              <button
                onClick={() => navigateTo('signup')}
                className="mt-8 w-full py-2.5 px-4 rounded-xl border border-[#D8E2F0] text-sm font-semibold hover:bg-gray-50 transition"
              >
                Sélectionner
              </button>
            </div>

          </div>

        </div>
      </section>

      {/* FOOTER */}
      <footer className="bg-white border-t border-[#D8E2F0] py-8 px-6 mt-auto">
        <div className="max-w-7xl mx-auto flex flex-col md:flex-row items-center justify-between gap-4 text-xs text-[#657895]">
          <p>© 2026 Entretien Garanti. L'IA accompagne votre démarche, elle ne garantit aucun résultat.</p>
          <div className="flex flex-wrap items-center gap-6">
            <a href="#features" className="hover:text-[#142746] transition">À propos</a>
            <a href="#features" className="hover:text-[#142746] transition">Fonctionnalités</a>
            <a href="#features" className="hover:text-[#142746] transition">Contact</a>
            <a href="#" className="hover:text-[#142746] transition">Politique de confidentialité</a>
            <a href="#" className="hover:text-[#142746] transition">Conditions d'utilisation</a>
          </div>
        </div>
      </footer>

    </div>
  );
}
