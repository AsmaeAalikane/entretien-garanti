import React, { useState, useEffect } from 'react';
import { useApp } from '../context/AppContext';
import { Sparkles, Eye, EyeOff, AlertCircle, Loader2, CheckCircle2 } from 'lucide-react';
import { getLocalizedApiErrorMessage } from '../services/apiService';

const t = {
  en: {
    backHome: "Back to home",
    badge: "CANDIDATE PORTAL",
    title: "Welcome back.",
    subtitle: "Sign in to pick up your job search right where you left off.",
    googleButton: "Continue with Google",
    googleNotice: "Google OAuth is coming soon. Please use the email form.",
    separator: "or with your email",
    emailLabel: "Email address",
    emailPlaceholder: "you@example.com",
    passwordLabel: "Password",
    passwordPlaceholder: "Your password",
    rememberMe: "Remember me",
    forgotPassword: "Forgot password?",
    forgotPasswordNotice: "Password reset will be available soon.",
    submitButton: "Sign in",
    submittingButton: "Signing in...",
    newHere: "New to Entretien Garanti?",
    createAccount: "Create an account",
    errRequired: "This field is required.",
    errEmail: "Please enter a valid email address."
  },
  fr: {
    backHome: "Retour à l'accueil",
    badge: "ESPACE CANDIDAT",
    title: "Ravi de vous revoir.",
    subtitle: "Connectez-vous pour reprendre votre recherche là où vous l'avez laissée.",
    googleButton: "Continuer avec Google",
    googleNotice: "La connexion Google sera bientôt disponible. Veuillez utiliser vos identifiants par e-mail.",
    separator: "ou avec votre email",
    emailLabel: "Adresse email",
    emailPlaceholder: "vous@exemple.ma",
    passwordLabel: "Mot de passe",
    passwordPlaceholder: "Votre mot de passe",
    rememberMe: "Se souvenir de moi",
    forgotPassword: "Mot de passe oublié ?",
    forgotPasswordNotice: "La réinitialisation du mot de passe sera bientôt disponible.",
    submitButton: "Se connecter",
    submittingButton: "Connexion en cours...",
    newHere: "Nouveau sur Entretien Garanti ?",
    createAccount: "Créer un compte",
    errRequired: "Ce champ est obligatoire.",
    errEmail: "Veuillez saisir une adresse email valide."
  }
};

export default function SignInPage() {
  const { 
    navigateTo, 
    login, 
    language, 
    showNotification, 
    prefilledEmail, 
    authFeedback, 
    clearAuthFeedback 
  } = useApp();
  const tr = t[language] || t.en;

  const [email, setEmail] = useState(() => prefilledEmail || '');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  const [error, setError] = useState('');
  const [isLoading, setIsLoading] = useState(false);

  // Synchronise si l'adresse email a été transmise après une inscription
  useEffect(() => {
    if (prefilledEmail) {
      setEmail(prefilledEmail);
    }
  }, [prefilledEmail]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    // Validation locale des champs avant appel HTTP
    if (!email.trim()) {
      setError(tr.errRequired);
      return;
    }

    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!emailRegex.test(email.trim())) {
      setError(tr.errEmail);
      return;
    }

    if (!password) {
      setError(tr.errRequired);
      return;
    }

    setIsLoading(true);
    try {
      await login({
        email: email.trim(),
        password,
        rememberMe
      });
      // Navigation vers le dashboard gérée par login()
    } catch (err) {
      setError(getLocalizedApiErrorMessage(err, language));
    } finally {
      setIsLoading(false);
    }
  };

  const handleGoogleClick = () => {
    showNotification(tr.googleNotice, "info");
  };

  const handleForgotPassword = (e) => {
    e.preventDefault();
    showNotification(tr.forgotPasswordNotice, "info");
  };

  return (
    <div className="min-h-screen grid grid-cols-1 lg:grid-cols-12 bg-white">
      
      {/* LEFT SIDE: Dark Navy Presentation */}
      <div className="lg:col-span-5 bg-[#0E1E38] text-white p-8 sm:p-12 lg:p-16 flex flex-col justify-between">
        
        {/* Logo */}
        <div 
          onClick={() => navigateTo('home')}
          className="flex items-center gap-3 cursor-pointer group w-fit"
          title={tr.backHome}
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
              alt="Espace Candidat"
              className="w-full h-auto rounded-xl object-contain"
              onError={(e) => {
                e.target.onerror = null;
                e.target.src = "/assets/auth_illustration_card.png";
              }}
            />
          </div>
        </div>

        {/* Bottom Testimonial / Description */}
        <div className="space-y-4">
          <h2 className="text-xl font-bold leading-snug">
            {language === 'en'
              ? "Accelerate your career with artificial intelligence."
              : "Propulsez votre carrière grâce à l'intelligence artificielle."}
          </h2>
          <p className="text-xs text-[#8A9EB8] leading-relaxed">
            {language === 'en'
              ? "Log in to check your tailored opportunities and monitor your applications."
              : "Connectez-vous pour retrouver vos opportunités ciblées et piloter vos candidatures."}
          </p>
          <div className="pt-2 flex items-center justify-between border-t border-white/10 text-xs text-[#8A9EB8]">
            <span>{tr.newHere}</span>
            <button 
              onClick={() => {
                clearAuthFeedback();
                navigateTo('signup');
              }}
              className="text-white font-semibold hover:underline"
            >
              {tr.createAccount}
            </button>
          </div>
        </div>

      </div>

      {/* RIGHT SIDE: Login Form */}
      <div className="lg:col-span-7 flex items-center justify-center p-8 sm:p-12 lg:p-16 bg-white overflow-y-auto">
        <div className="w-full max-w-md space-y-7">
          
          <div>
            <p className="text-xs font-bold uppercase tracking-wider text-[#6655F5] mb-2">
              {tr.badge}
            </p>
            <h1 className="text-3xl font-extrabold text-[#142746] tracking-tight">
              {tr.title}
            </h1>
            <p className="text-sm text-[#657895] mt-1.5">
              {tr.subtitle}
            </p>
          </div>

          {/* Social Sign in */}
          <button
            type="button"
            onClick={handleGoogleClick}
            disabled={isLoading}
            className="w-full py-3 px-4 border border-[#D8E2F0] hover:bg-gray-50 rounded-xl flex items-center justify-center gap-3 text-sm font-semibold text-[#142746] transition shadow-sm disabled:opacity-60 disabled:cursor-not-allowed"
          >
            <svg className="w-5 h-5" viewBox="0 0 24 24">
              <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/>
              <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
              <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z"/>
              <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z"/>
            </svg>
            <span>{tr.googleButton}</span>
          </button>

          {/* Centered Separator */}
          <div className="relative my-4">
            <div className="absolute inset-0 flex items-center">
              <div className="w-full border-t border-[#D8E2F0]"></div>
            </div>
            <div className="relative flex justify-center text-xs uppercase">
              <span className="bg-white px-3 text-[#657895] font-medium tracking-wider">
                {tr.separator}
              </span>
            </div>
          </div>

          {/* Message de confirmation de création de compte */}
          {authFeedback && (
            <div className="p-3.5 bg-emerald-50 border border-emerald-200 rounded-xl text-emerald-800 text-xs flex items-center gap-2.5">
              <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-600" />
              <span className="font-medium">{authFeedback.message}</span>
            </div>
          )}

          {/* Bannière d'erreur */}
          {error && (
            <div className="p-3.5 bg-red-50 border border-red-200 rounded-xl text-red-600 text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            
            {/* Email */}
            <div>
              <label className="block text-xs font-semibold text-[#142746] mb-1.5">
                {tr.emailLabel}
              </label>
              <input
                type="email"
                disabled={isLoading}
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  if (error) setError('');
                }}
                placeholder={tr.emailPlaceholder}
                className="w-full px-4 py-3 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] focus:ring-2 focus:ring-[#EAF0FF] outline-none text-sm transition disabled:bg-gray-50"
              />
            </div>

            {/* Mot de passe (jamais prérempli) */}
            <div>
              <label className="block text-xs font-semibold text-[#142746] mb-1.5">
                {tr.passwordLabel}
              </label>
              <div className="relative">
                <input
                  type={showPassword ? 'text' : 'password'}
                  disabled={isLoading}
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value);
                    if (error) setError('');
                  }}
                  placeholder={tr.passwordPlaceholder}
                  className="w-full px-4 py-3 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] focus:ring-2 focus:ring-[#EAF0FF] outline-none text-sm transition pr-11 disabled:bg-gray-50"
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

            {/* Remember & Forgot Password */}
            <div className="flex items-center justify-between text-xs pt-1">
              <label className="flex items-center gap-2 text-[#657895] cursor-pointer">
                <input
                  type="checkbox"
                  disabled={isLoading}
                  checked={rememberMe}
                  onChange={(e) => setRememberMe(e.target.checked)}
                  className="w-4 h-4 rounded text-[#142F59] border-[#D8E2F0] focus:ring-[#6655F5]"
                />
                <span>{tr.rememberMe}</span>
              </label>
              <a 
                href="#forgot" 
                onClick={handleForgotPassword}
                className="font-semibold text-[#142746] hover:text-[#6655F5] transition"
              >
                {tr.forgotPassword}
              </a>
            </div>

            {/* Submit Button */}
            <button
              type="submit"
              disabled={isLoading}
              className="w-full py-3.5 bg-[#142F59] hover:bg-[#19365F] text-white rounded-xl text-sm font-semibold transition shadow-md hover:shadow-lg mt-4 flex items-center justify-center gap-2 disabled:opacity-60 disabled:cursor-not-allowed"
            >
              {isLoading && <Loader2 className="w-4 h-4 animate-spin" />}
              <span>{isLoading ? tr.submittingButton : tr.submitButton}</span>
            </button>

          </form>

          {/* Bottom link */}
          <p className="text-center text-xs text-[#657895]">
            {tr.newHere}{' '}
            <button
              onClick={() => {
                clearAuthFeedback();
                navigateTo('signup');
              }}
              className="font-semibold text-[#142746] hover:text-[#6655F5] transition"
            >
              {tr.createAccount}
            </button>
          </p>

        </div>
      </div>

    </div>
  );
}
