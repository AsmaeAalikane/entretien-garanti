import React, { useState } from 'react';
import { useApp } from '../context/AppContext';
import { Sparkles, Eye, EyeOff, AlertCircle } from 'lucide-react';

export default function SignUpPage() {
  const { navigateTo, signup } = useApp();

  const [formData, setFormData] = useState({
    fullName: '',
    email: '',
    password: '',
    confirmPassword: '',
    agreeTerms: false
  });

  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = (e) => {
    e.preventDefault();
    setError('');

    if (!formData.fullName.trim()) {
      setError('Veuillez saisir votre nom complet.');
      return;
    }

    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!emailRegex.test(formData.email)) {
      setError('Veuillez saisir une adresse email valide.');
      return;
    }

    if (formData.password.length < 8) {
      setError('Le mot de passe doit comporter au moins 8 caractères.');
      return;
    }

    if (formData.password !== formData.confirmPassword) {
      setError('Les deux mots de passe ne correspondent pas.');
      return;
    }

    if (!formData.agreeTerms) {
      setError('Veuillez accepter les conditions d’utilisation.');
      return;
    }

    // Call context signup handler
    signup(formData);
  };

  return (
    <div className="min-h-screen grid grid-cols-1 lg:grid-cols-12 bg-white">
      
      {/* LEFT SIDE: Dark Navy Presentation */}
      <div className="lg:col-span-5 bg-[#0E1E38] text-white p-8 sm:p-12 lg:p-16 flex flex-col justify-between">
        
        {/* Logo */}
        <div 
          onClick={() => navigateTo('home')}
          className="flex items-center gap-3 cursor-pointer group w-fit"
          title="Retour à l'accueil"
        >
          <div className="w-10 h-10 rounded-xl bg-white flex items-center justify-center text-[#0E1E38] shadow-sm transition-transform group-hover:scale-105">
            <Sparkles className="w-5 h-5 text-[#0E1E38]" />
          </div>
          <span className="font-bold text-xl text-white tracking-tight">
            Entretien <span className="text-[#6655F5]">Garanti</span>
          </span>
        </div>

        {/* Center Illustration & Student Card */}
        <div className="my-10 flex flex-col items-center">
          <div className="relative w-full max-w-sm rounded-2xl overflow-hidden shadow-2xl border border-white/10 bg-white/5 p-2">
            <img 
              src="/assets/auth_student_card.png" 
              alt="Étudiant recherche d'emploi"
              className="w-full h-auto rounded-xl object-contain"
              onError={(e) => {
                e.target.onerror = null;
                e.target.src = "/assets/auth_illustration_card.png";
              }}
            />
          </div>
        </div>

        {/* Left Bottom Message */}
        <div className="space-y-4">
          <h2 className="text-2xl sm:text-3xl font-extrabold text-white leading-tight">
            Donnez une méthode à votre recherche d’emploi.
          </h2>
          <p className="text-sm text-[#8A9EB8] leading-relaxed">
            Créez votre espace pour relire vos données, comprendre vos matchs et suivre chaque candidature.
          </p>
          <div className="pt-2 text-sm text-[#8A9EB8]">
            Déjà membre ?{' '}
            <button
              onClick={() => navigateTo('login')}
              className="font-semibold text-white underline hover:text-purple-300 transition"
            >
              Se connecter
            </button>
          </div>
        </div>

      </div>

      {/* RIGHT SIDE: Registration Form */}
      <div className="lg:col-span-7 flex items-center justify-center p-8 sm:p-12 lg:p-16 bg-white overflow-y-auto">
        <div className="w-full max-w-md space-y-7">
          
          <div>
            <p className="text-xs font-bold uppercase tracking-wider text-[#6655F5] mb-2">
              CRÉER UN COMPTE
            </p>
            <h1 className="text-3xl font-extrabold text-[#142746] tracking-tight">
              Bienvenue parmi nous.
            </h1>
            <p className="text-sm text-[#657895] mt-1.5">
              Construisez un profil fiable pour des recommandations plus pertinentes.
            </p>
          </div>

          {/* Social Sign up */}
          <button
            type="button"
            onClick={() => {
              setFormData({
                fullName: 'Salma El Mansouri',
                email: 'salma.elmansouri@email.ma',
                password: 'password123',
                confirmPassword: 'password123',
                agreeTerms: true
              });
            }}
            className="w-full py-3 px-4 border border-[#D8E2F0] hover:bg-gray-50 rounded-xl flex items-center justify-center gap-3 text-sm font-semibold text-[#142746] transition shadow-sm"
          >
            <svg className="w-5 h-5" viewBox="0 0 24 24">
              <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/>
              <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
              <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z"/>
              <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z"/>
            </svg>
            <span>Continuer avec Google</span>
          </button>

          <div className="relative flex items-center justify-center">
            <div className="border-t border-[#D8E2F0] w-full"></div>
            <span className="bg-white px-3 text-xs text-[#657895] uppercase font-medium tracking-wider relative">
              ou avec votre email
            </span>
          </div>

          {error && (
            <div className="p-3.5 bg-red-50 border border-red-200 rounded-xl text-red-600 text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            
            {/* Nom complet */}
            <div>
              <label className="block text-xs font-semibold text-[#142746] mb-1.5">
                Nom complet
              </label>
              <input
                type="text"
                value={formData.fullName}
                onChange={(e) => setFormData({ ...formData, fullName: e.target.value })}
                placeholder="Ex. Salma El Mansouri"
                className="w-full px-4 py-3 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] focus:ring-2 focus:ring-[#EAF0FF] outline-none text-sm transition"
              />
            </div>

            {/* Email */}
            <div>
              <label className="block text-xs font-semibold text-[#142746] mb-1.5">
                Adresse email
              </label>
              <input
                type="email"
                value={formData.email}
                onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                placeholder="vous@exemple.ma"
                className="w-full px-4 py-3 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] focus:ring-2 focus:ring-[#EAF0FF] outline-none text-sm transition"
              />
            </div>

            {/* Mot de passe */}
            <div>
              <label className="block text-xs font-semibold text-[#142746] mb-1.5">
                Mot de passe
              </label>
              <div className="relative">
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={formData.password}
                  onChange={(e) => setFormData({ ...formData, password: e.target.value })}
                  placeholder="8 caractères minimum"
                  className="w-full px-4 py-3 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] focus:ring-2 focus:ring-[#EAF0FF] outline-none text-sm transition pr-11"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-3.5 top-1/2 -translate-y-1/2 text-[#657895] hover:text-[#142746]"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            {/* Confirmer le mot de passe */}
            <div>
              <label className="block text-xs font-semibold text-[#142746] mb-1.5">
                Confirmer le mot de passe
              </label>
              <input
                type="password"
                value={formData.confirmPassword}
                onChange={(e) => setFormData({ ...formData, confirmPassword: e.target.value })}
                placeholder="Répétez votre mot de passe"
                className="w-full px-4 py-3 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] focus:ring-2 focus:ring-[#EAF0FF] outline-none text-sm transition"
              />
            </div>

            {/* Conditions Checkbox */}
            <div className="flex items-start gap-2.5 pt-1">
              <input
                type="checkbox"
                id="terms"
                checked={formData.agreeTerms}
                onChange={(e) => setFormData({ ...formData, agreeTerms: e.target.checked })}
                className="mt-1 w-4 h-4 rounded text-[#142F59] border-[#D8E2F0] focus:ring-[#6655F5]"
              />
              <label htmlFor="terms" className="text-xs text-[#657895] leading-relaxed cursor-pointer select-none">
                J'accepte les conditions d'utilisation et la politique de confidentialité.
              </label>
            </div>

            {/* Submit Button */}
            <button
              type="submit"
              className="w-full py-3.5 bg-[#142F59] hover:bg-[#19365F] text-white rounded-xl text-sm font-semibold transition shadow-md hover:shadow-lg mt-2"
            >
              Créer mon compte
            </button>

          </form>

          {/* Bottom link */}
          <p className="text-center text-xs text-[#657895]">
            Vous avez déjà un compte ?{' '}
            <button
              onClick={() => navigateTo('login')}
              className="font-semibold text-[#142746] hover:text-[#6655F5] transition"
            >
              Se connecter
            </button>
          </p>

        </div>
      </div>

    </div>
  );
}
