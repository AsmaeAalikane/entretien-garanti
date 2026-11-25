import React, { useState } from 'react';
import { useApp } from '../context/AppContext';
import { Sparkles, Eye, EyeOff, AlertCircle, Loader2, Check } from 'lucide-react';
import { getUtf8ByteLength, getLocalizedApiErrorMessage } from '../services/apiService';

// Textes bilingues FR / EN
const t = {
  en: {
    backHome: "Back to home",
    leftTitle: "Bring method to your job search.",
    leftDesc: "Create your space to review your data, understand match scores, and track every application.",
    alreadyMember: "Already a member?",
    signInLink: "Sign in",
    badge: "CREATE AN ACCOUNT",
    title: "Welcome aboard.",
    subtitle: "Build a reliable profile for tailored job recommendations.",
    googleButton: "Continue with Google",
    googleNotice: "Google OAuth is coming soon. Please use the email form.",
    separator: "or with your email",
    fullNameLabel: "Full name",
    fullNamePlaceholder: "e.g. Alex Morgan",
    emailLabel: "Email address",
    emailPlaceholder: "you@example.com",
    passwordLabel: "Password",
    passwordPlaceholder: "8 characters minimum",
    confirmPasswordLabel: "Confirm password",
    confirmPasswordPlaceholder: "Repeat your password",
    submitButton: "Create my account",
    submittingButton: "Creating account...",
    haveAccount: "Already have an account?",
    pwdConditionsTitle: "Password requirements:",
    pwdReqLength: "At least 8 characters",
    pwdReqUpper: "At least one uppercase letter",
    pwdReqLower: "At least one lowercase letter",
    pwdReqNumber: "At least one number",
    // Messages d'erreurs stricts du tableau de spécification
    errRequired: "This field is required.",
    errEmail: "Please enter a valid email address.",
    errPassMatch: "Passwords do not match.",
    errPassMin: "Password must contain at least 8 characters.",
    errPassUpper: "Password must contain at least one uppercase letter.",
    errPassLower: "Password must contain at least one lowercase letter.",
    errPassNumber: "Password must contain at least one number.",
    errPassMax: "Password is too long."
  },
  fr: {
    backHome: "Retour à l'accueil",
    leftTitle: "Donnez une méthode à votre recherche d’emploi.",
    leftDesc: "Créez votre espace pour relire vos données, comprendre vos matchs et suivre chaque candidature.",
    alreadyMember: "Déjà membre ?",
    signInLink: "Se connecter",
    badge: "CRÉER UN COMPTE",
    title: "Bienvenue parmi nous.",
    subtitle: "Construisez un profil fiable pour des recommandations plus pertinentes.",
    googleButton: "Continuer avec Google",
    googleNotice: "La connexion Google sera bientôt disponible. Veuillez utiliser l'inscription par e-mail.",
    separator: "ou avec votre email",
    fullNameLabel: "Nom complet",
    fullNamePlaceholder: "Ex. Salma El Mansouri",
    emailLabel: "Adresse email",
    emailPlaceholder: "vous@exemple.ma",
    passwordLabel: "Mot de passe",
    passwordPlaceholder: "8 caractères minimum",
    confirmPasswordLabel: "Confirmer le mot de passe",
    confirmPasswordPlaceholder: "Répétez votre mot de passe",
    submitButton: "Créer mon compte",
    submittingButton: "Création en cours...",
    haveAccount: "Vous avez déjà un compte ?",
    pwdConditionsTitle: "Conditions du mot de passe :",
    pwdReqLength: "Au moins 8 caractères",
    pwdReqUpper: "Au moins une lettre majuscule",
    pwdReqLower: "Au moins une lettre minuscule",
    pwdReqNumber: "Au moins un chiffre",
    // Messages d'erreurs stricts du tableau de spécification
    errRequired: "Ce champ est obligatoire.",
    errEmail: "Veuillez saisir une adresse email valide.",
    errPassMatch: "Les mots de passe ne correspondent pas.",
    errPassMin: "Le mot de passe doit contenir au moins 8 caractères.",
    errPassUpper: "Le mot de passe doit contenir au moins une majuscule.",
    errPassLower: "Le mot de passe doit contenir au moins une minuscule.",
    errPassNumber: "Le mot de passe doit contenir au moins un chiffre.",
    errPassMax: "Le mot de passe est trop long."
  }
};

export default function SignUpPage() {
  const { navigateTo, signup, language, showNotification } = useApp();
  const tr = t[language] || t.en;

  const [formData, setFormData] = useState({
    fullName: '',
    email: '',
    password: '',
    confirmPassword: ''
  });

  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [isLoading, setIsLoading] = useState(false);

  // Conditions dynamiques du mot de passe
  const pwd = formData.password;
  const pwdReqs = {
    length: pwd.length >= 8,
    upper: /[A-Z]/.test(pwd),
    lower: /[a-z]/.test(pwd),
    number: /[0-9]/.test(pwd),
    byteLimit: getUtf8ByteLength(pwd) <= 72,
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    // 1. Champ obligatoire : Nom complet
    if (!formData.fullName.trim()) {
      setError(tr.errRequired);
      return;
    }

    // 2. Champ obligatoire : Email
    if (!formData.email.trim()) {
      setError(tr.errRequired);
      return;
    }

    // 3. Email valide
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!emailRegex.test(formData.email.trim())) {
      setError(tr.errEmail);
      return;
    }

    // 4. Champ obligatoire : Mot de passe
    if (!formData.password) {
      setError(tr.errRequired);
      return;
    }

    // 5. Mot de passe trop court (< 8 caractères)
    if (formData.password.length < 8) {
      setError(tr.errPassMin);
      return;
    }

    // 6. Majuscule manquante
    if (!/[A-Z]/.test(formData.password)) {
      setError(tr.errPassUpper);
      return;
    }

    // 7. Minuscule manquante
    if (!/[a-z]/.test(formData.password)) {
      setError(tr.errPassLower);
      return;
    }

    // 8. Chiffre manquant
    if (!/[0-9]/.test(formData.password)) {
      setError(tr.errPassNumber);
      return;
    }

    // 9. Mot de passe supérieur à 72 octets UTF-8
    if (getUtf8ByteLength(formData.password) > 72) {
      setError(tr.errPassMax);
      return;
    }

    // 10. Mots de passe différents
    if (formData.password !== formData.confirmPassword) {
      setError(tr.errPassMatch);
      return;
    }

    // 11. Appel réel à l'API d'inscription
    setIsLoading(true);
    try {
      await signup({
        fullName: formData.fullName,
        email: formData.email,
        password: formData.password
      });
      // Redirection automatique vers SignInPage avec confirmation assurée par signup()
    } catch (err) {
      setError(getLocalizedApiErrorMessage(err, language));
    } finally {
      setIsLoading(false);
    }
  };

  const handleGoogleClick = () => {
    showNotification(tr.googleNotice, "info");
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
            {tr.leftTitle}
          </h2>
          <p className="text-xs text-[#8A9EB8] leading-relaxed">
            {tr.leftDesc}
          </p>
          <div className="pt-2 flex items-center justify-between border-t border-white/10 text-xs text-[#8A9EB8]">
            <span>{tr.alreadyMember}</span>
            <button 
              onClick={() => navigateTo('login')}
              className="text-white font-semibold hover:underline"
            >
              {tr.signInLink}
            </button>
          </div>
        </div>

      </div>

      {/* RIGHT SIDE: Registration Form */}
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

          {/* Social Sign up */}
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
                {tr.fullNameLabel}
              </label>
              <input
                type="text"
                disabled={isLoading}
                value={formData.fullName}
                onChange={(e) => setFormData({ ...formData, fullName: e.target.value })}
                placeholder={tr.fullNamePlaceholder}
                className="w-full px-4 py-3 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] focus:ring-2 focus:ring-[#EAF0FF] outline-none text-sm transition disabled:bg-gray-50"
              />
            </div>

            {/* Email */}
            <div>
              <label className="block text-xs font-semibold text-[#142746] mb-1.5">
                {tr.emailLabel}
              </label>
              <input
                type="email"
                disabled={isLoading}
                value={formData.email}
                onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                placeholder={tr.emailPlaceholder}
                className="w-full px-4 py-3 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] focus:ring-2 focus:ring-[#EAF0FF] outline-none text-sm transition disabled:bg-gray-50"
              />
            </div>

            {/* Mot de passe */}
            <div>
              <label className="block text-xs font-semibold text-[#142746] mb-1.5">
                {tr.passwordLabel}
              </label>
              <div className="relative">
                <input
                  type={showPassword ? 'text' : 'password'}
                  disabled={isLoading}
                  value={formData.password}
                  onChange={(e) => setFormData({ ...formData, password: e.target.value })}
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

              {/* Indicateur dynamique des conditions du mot de passe */}
              {formData.password.length > 0 && (
                <div className="mt-2.5 p-3 bg-[#F8FAFC] border border-[#E2E8F0] rounded-xl text-xs space-y-1.5">
                  <p className="text-[11px] font-semibold text-[#657895] uppercase tracking-wider mb-1">
                    {tr.pwdConditionsTitle}
                  </p>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                    <div className={`flex items-center gap-1.5 transition-colors ${pwdReqs.length ? 'text-emerald-600 font-medium' : 'text-[#657895]'}`}>
                      <Check className={`w-3.5 h-3.5 shrink-0 ${pwdReqs.length ? 'text-emerald-600' : 'text-[#CBD5E1]'}`} />
                      <span>{tr.pwdReqLength}</span>
                    </div>
                    <div className={`flex items-center gap-1.5 transition-colors ${pwdReqs.upper ? 'text-emerald-600 font-medium' : 'text-[#657895]'}`}>
                      <Check className={`w-3.5 h-3.5 shrink-0 ${pwdReqs.upper ? 'text-emerald-600' : 'text-[#CBD5E1]'}`} />
                      <span>{tr.pwdReqUpper}</span>
                    </div>
                    <div className={`flex items-center gap-1.5 transition-colors ${pwdReqs.lower ? 'text-emerald-600 font-medium' : 'text-[#657895]'}`}>
                      <Check className={`w-3.5 h-3.5 shrink-0 ${pwdReqs.lower ? 'text-emerald-600' : 'text-[#CBD5E1]'}`} />
                      <span>{tr.pwdReqLower}</span>
                    </div>
                    <div className={`flex items-center gap-1.5 transition-colors ${pwdReqs.number ? 'text-emerald-600 font-medium' : 'text-[#657895]'}`}>
                      <Check className={`w-3.5 h-3.5 shrink-0 ${pwdReqs.number ? 'text-emerald-600' : 'text-[#CBD5E1]'}`} />
                      <span>{tr.pwdReqNumber}</span>
                    </div>
                  </div>
                  {!pwdReqs.byteLimit && (
                    <p className="text-red-500 font-medium text-[11px] mt-1">
                      {tr.errPassMax}
                    </p>
                  )}
                </div>
              )}
            </div>

            {/* Confirmer le mot de passe */}
            <div>
              <label className="block text-xs font-semibold text-[#142746] mb-1.5">
                {tr.confirmPasswordLabel}
              </label>
              <input
                type="password"
                disabled={isLoading}
                value={formData.confirmPassword}
                onChange={(e) => setFormData({ ...formData, confirmPassword: e.target.value })}
                placeholder={tr.confirmPasswordPlaceholder}
                className="w-full px-4 py-3 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] focus:ring-2 focus:ring-[#EAF0FF] outline-none text-sm transition disabled:bg-gray-50"
              />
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
            {tr.haveAccount}{' '}
            <button
              onClick={() => navigateTo('login')}
              className="font-semibold text-[#142746] hover:text-[#6655F5] transition"
            >
              {tr.signInLink}
            </button>
          </p>

        </div>
      </div>

    </div>
  );
}
