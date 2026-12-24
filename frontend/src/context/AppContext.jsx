import React, { createContext, useContext, useState, useEffect, useRef } from 'react';
import { emptyData, demoData } from '../data/initialData';
import { apiService, ApiError } from '../services/apiService';

// Assurer que le thème clair est systématiquement actif
if (typeof document !== 'undefined') {
  document.documentElement.classList.remove('dark');
}

const AppContext = createContext();

/**
 * Convertit le profil CV renvoyé par POST /cv/upload vers le format affiché par UploadCvPage.
 */
export function profilVersCvExtrait(profil) {
  const p = profil || {};
  const identite = p.identite || {};
  const lieu = [identite.ville, identite.pays].filter(Boolean).join(', ');
  const periode = (x) => [x.date_debut, x.en_cours ? 'en cours' : x.date_fin].filter(Boolean).join(' – ');
  const ligne = (parties, x) => {
    const texte = parties.filter(Boolean).join(' — ');
    const dates = periode(x);
    return dates ? `${texte} (${dates})` : texte;
  };
  const competences = p.competences || {};
  return {
    personal: [identite.nom_complet, lieu].filter(Boolean).join(' · '),
    experiences: (p.experiences || []).map((x) => ligne([x.poste, x.entreprise], x)).join('\n'),
    education: (p.formations || []).map((x) => ligne([x.diplome, x.etablissement], x)).join('\n'),
    skills: Array.from(new Set([...(competences.techniques || []), ...(competences.outils || [])])),
    languages: (p.langues || [])
      .map((l) => (l.niveau ? `${l.langue} (${l.niveau})` : l.langue))
      .filter(Boolean)
      .join(', ')
  };
}

/**
 * Message lisible d'une erreur API, y compris les refus de quota (detail.message).
 */
function messageErreur(err, defaut) {
  return err?.data?.detail?.message || err?.message || defaut;
}

// Clés de persistance locale
const TOKEN_KEY = 'eg_access_token';
const STORAGE_TYPE_KEY = 'eg_storage_type'; // 'local' | 'session'
const USER_KEY = 'eg_user_data';
const PAGE_KEY = 'eg_current_page';

/**
 * Récupère le jeton JWT sauvegardé (dans localStorage ou sessionStorage)
 */
function getStoredToken() {
  try {
    return localStorage.getItem(TOKEN_KEY) || sessionStorage.getItem(TOKEN_KEY) || null;
  } catch (_) {
    return null;
  }
}

/**
 * Enregistre le jeton et le profil selon l'option "Se souvenir de moi"
 */
function setStoredAuth(token, user, rememberMe) {
  try {
    // Nettoyer les deux stockages avant de réaffecter
    localStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    sessionStorage.removeItem(USER_KEY);
    localStorage.removeItem(STORAGE_TYPE_KEY);
    sessionStorage.removeItem(STORAGE_TYPE_KEY);

    const target = rememberMe ? localStorage : sessionStorage;
    target.setItem(TOKEN_KEY, token);
    target.setItem(STORAGE_TYPE_KEY, rememberMe ? 'local' : 'session');
    if (user) {
      target.setItem(USER_KEY, JSON.stringify(user));
    }
  } catch (_) {}
}

/**
 * Supprime toute trace de session locale
 */
function clearStoredAuth() {
  try {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(STORAGE_TYPE_KEY);
    localStorage.removeItem(USER_KEY);
    sessionStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(STORAGE_TYPE_KEY);
    sessionStorage.removeItem(USER_KEY);
    sessionStorage.removeItem('eg_session');
  } catch (_) {}
}

export const AppProvider = ({ children }) => {
  // Navigation & Page State
  const [currentPage, setCurrentPage] = useState(() => {
    try {
      return sessionStorage.getItem(PAGE_KEY) || 'home';
    } catch (_) {
      return 'home';
    }
  });

  // Auth State
  const [token, setToken] = useState(() => getStoredToken());
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [isAuthChecking, setIsAuthChecking] = useState(true);

  // Pile d'historique pour le bouton Précédent (popstate)
  const pageHistoryRef = useRef([]);
  const unsavedGuardRef = useRef(null);
  const registerUnsavedGuard = (guard) => {
    unsavedGuardRef.current = guard;
  };

  // Mode démo pour évaluation académique (données fictives vs réelles)
  const [isDemoMode, setIsDemoMode] = useState(false);

  // ── Langue (Anglais par défaut / Français) ──────────────────────────────────
  const [language, setLanguage] = useState('en'); // 'en' | 'fr'
  const toggleLanguage = () => setLanguage(prev => prev === 'en' ? 'fr' : 'en');

  // ── Données Métier ─────────────────────────────────────────────────────────
  const [userData, setUserData] = useState(() => {
    try {
      const cached = localStorage.getItem(USER_KEY) || sessionStorage.getItem(USER_KEY);
      if (cached) {
        return { ...emptyData.user, ...JSON.parse(cached) };
      }
    } catch (_) {}
    return emptyData.user;
  });

  const [kpis, setKpis] = useState(emptyData.kpis);
  const [chartData, setChartData] = useState(emptyData.chartData);
  const [applications, setApplications] = useState(emptyData.applications);
  const [offers, setOffers] = useState(emptyData.offers);
  const [offersLoading, setOffersLoading] = useState(false);
  const [offersError, setOffersError] = useState(null);
  const [offersMessage, setOffersMessage] = useState(null);
  const [documents, setDocuments] = useState(emptyData.documents);
  const [extractedCv, setExtractedCv] = useState(emptyData.extractedCv);
  const [selectedOffer, setSelectedOffer] = useState(null);
  const [selectedDocument, setSelectedDocument] = useState(null);

  // Notification Toast State
  const [notification, setNotification] = useState(null);

  // Feedback d'authentification (ex: confirmation post-inscription pour SignInPage)
  const [authFeedback, setAuthFeedback] = useState(null);
  const [prefilledEmail, setPrefilledEmail] = useState('');

  const clearAuthFeedback = () => setAuthFeedback(null);

  const showNotification = (message, type = 'info') => {
    setNotification({ message, type });
    setTimeout(() => {
      setNotification(null);
    }, 4500);
  };

  // ── Vérification initiale du jeton auprès de FastAPI (/me) ──────────────────
  useEffect(() => {
    let isMounted = true;

    async function verifyInitialSession() {
      const savedToken = getStoredToken();
      if (!savedToken) {
        if (isMounted) {
          setIsAuthenticated(false);
          setIsAuthChecking(false);
        }
        return;
      }

      try {
        const currentUser = await apiService.getCurrentUser(savedToken);
        if (isMounted) {
          setToken(savedToken);
          setIsAuthenticated(true);
          setUserData(prev => ({
            ...prev,
            id: currentUser.id,
            email: currentUser.email,
            name: currentUser.full_name || currentUser.email.split('@')[0],
          }));
        }
      } catch (err) {
        if (err.status === 401) {
          // Token expiré ou invalide : déconnexion automatique
          clearStoredAuth();
          if (isMounted) {
            setToken(null);
            setIsAuthenticated(false);
            setUserData(emptyData.user);
            const authPages = ['dashboard', 'profile', 'upload_cv', 'offers', 'history', 'documents', 'suivi'];
            if (authPages.includes(currentPage)) {
              setCurrentPage('login');
              showNotification(
                language === 'en'
                  ? "Your session has expired. Please log in again."
                  : "Votre session a expiré. Veuillez vous reconnecter.",
                "warning"
              );
            }
          }
        } else {
          // Erreur réseau ou backend inaccessible :
          // Ne pas détruire le jeton stocké mais refuser l'accès aux données privées
          if (isMounted) {
            setIsAuthenticated(false);
            const authPages = ['dashboard', 'profile', 'upload_cv', 'offers', 'history', 'documents', 'suivi'];
            if (authPages.includes(currentPage)) {
              setCurrentPage('login');
              showNotification(
                language === 'en'
                  ? "Unable to reach the server to verify your session. Please sign in again."
                  : "Impossible de joindre le serveur pour vérifier votre session. Veuillez vous reconnecter.",
                "warning"
              );
            }
          }
        }
      } finally {
        if (isMounted) {
          setIsAuthChecking(false);
        }
      }
    }

    verifyInitialSession();

    return () => { isMounted = false; };
  }, []);

  // ── Sauvegarde de la page courante dans sessionStorage ─────────────────────
  useEffect(() => {
    try {
      sessionStorage.setItem(PAGE_KEY, currentPage);
    } catch (_) {}
  }, [currentPage]);

  // ── Navigation & Gestion de l'historique ──────────────────────────────────
  const navigateTo = (page) => {
    if (unsavedGuardRef.current) {
      const confirmation = unsavedGuardRef.current(page);
      if (confirmation && !window.confirm(confirmation)) return;
    }
    const authPages = ['dashboard', 'profile', 'upload_cv', 'offers', 'history', 'documents', 'suivi'];
    if (authPages.includes(page) && !isAuthenticated) {
      setCurrentPage('login');
      showNotification(
        language === 'en'
          ? "Please sign in to access this page."
          : "Veuillez vous connecter pour accéder à cet espace.",
        "warning"
      );
      return;
    }

    pageHistoryRef.current = [...pageHistoryRef.current, currentPage];
    window.history.pushState({ page }, '', '');
    setCurrentPage(page);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  // Écouteur de la flèche arrière du navigateur
  useEffect(() => {
    const handlePopState = () => {
      if (unsavedGuardRef.current) {
        const confirmation = unsavedGuardRef.current('autre page');
        if (confirmation && !window.confirm(confirmation)) {
          window.history.pushState({ page: currentPage }, '', '');
          return;
        }
      }
      const history = pageHistoryRef.current;
      if (history.length > 0) {
        const prevPage = history[history.length - 1];
        pageHistoryRef.current = history.slice(0, -1);
        setCurrentPage(prevPage);
        window.scrollTo({ top: 0, behavior: 'smooth' });
      }
    };
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, [currentPage]);

  // ── AUTHENTIFICATION RÉELLE ────────────────────────────────────────────────

  /**
   * Connexion réelle avec l'API FastAPI.
   * Récupère le token, appelle /me, met à jour la session et redirige vers dashboard.
   */
  const login = async ({ email, password, rememberMe = true }) => {
    clearAuthFeedback();

    // 1. Récupération du jeton JWT
    const tokenData = await apiService.login({ email, password });
    const accessToken = tokenData.access_token;

    // 2. Récupération du profil réel auprès de FastAPI
    const profile = await apiService.getCurrentUser(accessToken);

    const userPayload = {
      ...emptyData.user,
      id: profile.id,
      email: profile.email,
      name: profile.full_name || profile.email.split('@')[0],
      avatar: "/assets/avatar.png",
    };

    // 3. Stockage selon l'option "Se souvenir de moi"
    setStoredAuth(accessToken, userPayload, rememberMe);

    // 4. Mise à jour de l'état React
    setToken(accessToken);
    setUserData(userPayload);
    setIsAuthenticated(true);

    showNotification(
      language === 'en'
        ? "Sign in successful! Welcome to your candidate portal."
        : "Connexion réussie ! Bienvenue sur votre espace candidat.",
      "success"
    );

    pageHistoryRef.current = [];
    window.history.pushState({ page: 'dashboard' }, '', '');
    setCurrentPage('dashboard');

    return profile;
  };

  /**
   * Inscription réelle avec l'API FastAPI.
   * Crée l'utilisateur via POST /api/v1/auth/register, prépare le message
   * de succès et redirige automatiquement vers SignInPage.
   * Ne crée AUCUNE session automatique, ne stocke aucun token.
   */
  const signup = async ({ email, password, fullName }) => {
    // 1. Inscription via POST /api/v1/auth/register (status 201 Created)
    const createdUser = await apiService.register({ email, password, fullName });

    // 2. Préparation des messages de confirmation pour la page de connexion
    const successMsg = language === 'en'
      ? "Your account has been created successfully. You can now sign in."
      : "Votre compte a été créé avec succès. Vous pouvez maintenant vous connecter.";

    setPrefilledEmail(email.trim());
    setAuthFeedback({ message: successMsg, type: 'success' });

    // 3. Redirection automatique vers la page de connexion
    pageHistoryRef.current = [];
    window.history.pushState({ page: 'login' }, '', '');
    setCurrentPage('login');

    showNotification(successMsg, "success");

    return createdUser;
  };

  /**
   * Déconnexion complète.
   * Nettoie les jetons, réinitialise les données privées et redirige vers l'accueil.
   */
  const logout = () => {
    clearStoredAuth();
    setToken(null);
    setIsAuthenticated(false);
    setUserData(emptyData.user);
    setApplications([]);
    setOffers([]);
    setOffersError(null);
    setOffersMessage(null);
    setSelectedOffer(null);
    setDocuments([]);
    setExtractedCv(null);
    clearAuthFeedback();
    pageHistoryRef.current = [];
    window.history.pushState({ page: 'home' }, '', '');
    setCurrentPage('home');
    showNotification(
      language === 'en'
        ? "You have been successfully signed out."
        : "Vous avez été déconnecté avec succès.",
      "info"
    );
  };

  // ── Offres recommandées & Matching IA (Section 3) ──────────────────────────
  const fetchRecommendedOffers = async () => {
    if (isDemoMode) {
      setOffers(demoData.offers);
      setOffersError(null);
      setOffersMessage(null);
      return demoData.offers;
    }
    if (!token) {
      return [];
    }

    setOffersLoading(true);
    setOffersError(null);
    try {
      const result = await apiService.getRecommendedOffers(token, { limit: 50, offset: 0 });
      setOffers(result.items);
      setOffersMessage(result.message);
      setSelectedOffer(result.items.length > 0 ? result.items[0] : null);
      return result.items;
    } catch (err) {
      if (err.status === 401) {
        clearStoredAuth();
        setToken(null);
        setIsAuthenticated(false);
        setCurrentPage('login');
      } else {
        setOffersError(err.message || "Impossible de charger les offres recommandées.");
      }
      setOffers([]);
      return [];
    } finally {
      setOffersLoading(false);
    }
  };

  const launchMatching = async () => {
    if (isDemoMode) {
      setOffers(demoData.offers);
      showNotification("Mode démo : offres d'exemple actualisées.", "info");
      return demoData.offers;
    }
    if (!token) {
      showNotification("Veuillez vous connecter pour lancer le matching.", "warning");
      return [];
    }

    setOffersLoading(true);
    setOffersError(null);
    setOffersMessage(null);
    try {
      const results = await apiService.launchMatching(token);
      const items = await fetchRecommendedOffers();
      const count = Array.isArray(results) ? results.length : items.length;
      showNotification(
        language === 'en'
          ? `Matching completed (${count} offer(s) analyzed)!`
          : `Matching IA terminé (${count} offre(s) analysée(s)) !`,
        "success"
      );
      return items;
    } catch (err) {
      const msg = err.message || "Impossible de lancer le matching IA.";
      setOffersError(msg);
      showNotification(msg, "warning");
      return [];
    } finally {
      setOffersLoading(false);
    }
  };

  useEffect(() => {
    if (currentPage === 'offers' && isAuthenticated && !isDemoMode && token) {
      fetchRecommendedOffers();
    }
  }, [currentPage, isAuthenticated, isDemoMode, token]);

  // ── Gestion du mode démo (académique) ──────────────────────────────────────
  const applyDataMode = (useDemo) => {
    const source = useDemo ? demoData : emptyData;
    if (useDemo) {
      setUserData(source.user);
    } else {
      // En mode initial, conserver au moins l'identité connectée si existante
      setUserData(prev => ({
        ...emptyData.user,
        id: prev.id,
        email: prev.email,
        name: prev.name
      }));
    }
    setKpis(source.kpis);
    setChartData(source.chartData);
    setApplications(source.applications);
    setOffers(source.offers);
    setOffersError(null);
    setOffersMessage(null);
    setDocuments(source.documents);
    setExtractedCv(source.extractedCv);
    setSelectedOffer(source.offers && source.offers.length > 0 ? source.offers[0] : null);
    setSelectedDocument(source.documents && source.documents.length > 0 ? source.documents[0] : null);
  };

  const toggleDemoMode = () => {
    const nextMode = !isDemoMode;
    setIsDemoMode(nextMode);
    applyDataMode(nextMode);
    showNotification(
      nextMode
        ? (language === 'en' ? "Demo mode enabled (sample data)." : "Mode Démonstration activé.")
        : (language === 'en' ? "Initial mode enabled (blank data)." : "Mode Initial activé."),
      "info"
    );
  };

  const updateProfile = (updatedFields) => {
    setUserData(prev => {
      const merged = { ...prev, ...updatedFields };
      let score = 0;
      if (merged.name) score += 15;
      if (merged.email) score += 15;
      if (merged.phone) score += 10;
      if (merged.location) score += 10;
      if (merged.title) score += 15;
      if (merged.bio) score += 15;
      if (merged.experiences && merged.experiences.length > 0) score += 10;
      if (merged.skills && merged.skills.length > 0) score += 10;
      merged.completionPercentage = Math.min(100, score);
      return merged;
    });
    showNotification(
      language === 'en' ? "Profile changes saved!" : "Modifications du profil enregistrées !",
      "success"
    );
  };

  const uploadCvSimulate = (filename = "mon_cv.pdf") => {
    const extracted = {
      personal: userData.name ? `${userData.name} · ${userData.location || "Casablanca, Maroc"}` : "Candidat · Casablanca, Maroc",
      experiences: "Expérience professionnelle à valider",
      education: "Formation académique à valider",
      skills: ["Python", "SQL", "Analyse de données"],
      languages: "Français, anglais"
    };
    setExtractedCv(extracted);
    showNotification(
      language === 'en' ? "Resume parsed by AI!" : "CV importé et analysé par l'IA !",
      "success"
    );
  };

  /**
   * Import réel du CV (hors mode démo) : analyse côté serveur puis affichage pour validation.
   * Renvoie vrai si l'analyse a réussi.
   */
  const uploadCv = async (file) => {
    if (isDemoMode) {
      uploadCvSimulate(file?.name);
      return true;
    }
    if (!token) {
      showNotification("Veuillez vous connecter pour importer votre CV.", "warning");
      return false;
    }
    try {
      const resultat = await apiService.extractCv(file, token);
      setExtractedCv(profilVersCvExtrait(resultat?.profil));
      showNotification(
        language === 'en' ? "Resume analyzed and saved!" : "CV analysé et enregistré !",
        "success"
      );
      return true;
    } catch (err) {
      if (err.status === 401) {
        clearStoredAuth();
        setToken(null);
        setIsAuthenticated(false);
        setCurrentPage('login');
        return false;
      }
      showNotification(messageErreur(err, "Impossible d'analyser ce CV."), "warning");
      return false;
    }
  };

  const confirmAndSaveExtractedCv = () => {
    if (extractedCv) {
      setUserData(prev => ({
        ...prev,
        skills: Array.from(new Set([...(prev.skills || []), ...(extractedCv.skills || [])])),
        completionPercentage: 80
      }));
    }
    if (!isDemoMode && token) {
      // Le profil vient de changer : les scores sont recalculés en arrière-plan.
      launchMatching();
    }
    showNotification(
      language === 'en' ? "Extracted data confirmed and profile updated!" : "Données confirmées et profil mis à jour !",
      "success"
    );
    setCurrentPage('profile');
  };

  const prepareApplication = async (offer) => {
    if (!isDemoMode) {
      if (!token) {
        showNotification("Veuillez vous connecter pour préparer une candidature.", "warning");
        return;
      }
      showNotification(
        language === 'en' ? "Writing your cover letter…" : "Rédaction de la lettre de motivation…",
        "info"
      );
      try {
        const lettre = await apiService.generateCoverLetter(token, offer.id, language === 'en' ? 'en' : 'fr');
        await apiService.createApplication(token, {
          idMatching: offer.idMatching,
          idOffre: offer.id,
          lettre: lettre.texte
        });
        setOffers(prev => prev.map(o => (o.id === offer.id ? { ...o, dejaCandidat: true } : o)));
        showNotification(
          language === 'en' ? `Application prepared for ${offer.title}!` : `Dossier préparé pour l'offre ${offer.title} !`,
          "success"
        );
        setCurrentPage('documents');
      } catch (err) {
        if (err.status === 401) {
          clearStoredAuth();
          setToken(null);
          setIsAuthenticated(false);
          setCurrentPage('login');
          return;
        }
        showNotification(messageErreur(err, "Impossible de préparer cette candidature."), "warning");
      }
      return;
    }

    const newDoc = {
      id: Date.now(),
      title: "Lettre de motivation",
      badge: "IA",
      type: "cover_letter",
      company: offer.company,
      position: offer.title,
      date: language === 'en' ? "Today" : "Aujourd'hui",
      fullDate: new Date().toLocaleDateString(language === 'en' ? 'en-US' : 'fr-FR', { day: 'numeric', month: 'long', year: 'numeric' }),
      selected: true,
      content: language === 'en'
        ? `Dear Hiring Manager at ${offer.company},\n\nI am writing to express my strong interest in the ${offer.title} position...\n\nSincerely,\n${userData.name || 'Candidate'}`
        : `À l'attention du Responsable Recrutement de ${offer.company},\n\nJe souhaite vous proposer ma candidature pour le poste de ${offer.title}...\n\nCordialement,\n${userData.name || 'Candidat'}`
    };

    setDocuments(prev => [newDoc, ...prev]);
    setSelectedDocument(newDoc);
    showNotification(
      language === 'en' ? `Application prepared for ${offer.title}!` : `Dossier préparé pour l'offre ${offer.title} !`,
      "success"
    );
    setCurrentPage('documents');
  };

  const updateDocumentContent = (docId, newContent) => {
    setDocuments(prev => prev.map(doc => doc.id === docId ? { ...doc, content: newContent } : doc));
    if (selectedDocument && selectedDocument.id === docId) {
      setSelectedDocument(prev => ({ ...prev, content: newContent }));
    }
    showNotification(
      language === 'en' ? "Document saved." : "Modifications du document enregistrées.",
      "success"
    );
  };

  return (
    <AppContext.Provider
      value={{
        currentPage,
        isAuthenticated,
        isAuthChecking,
        token,
        isDemoMode,
        language,
        toggleLanguage,
        userData,
        kpis,
        chartData,
        applications,
        offers,
        offersLoading,
        offersError,
        offersMessage,
        documents,
        extractedCv,
        selectedOffer,
        selectedDocument,
        notification,
        authFeedback,
        prefilledEmail,
        setPrefilledEmail,
        setAuthFeedback,
        clearAuthFeedback,
        navigateTo,
        registerUnsavedGuard,
        login,
        signup,
        logout,
        toggleDemoMode,
        updateProfile,
        uploadCvSimulate,
        uploadCv,
        confirmAndSaveExtractedCv,
        prepareApplication,
        updateDocumentContent,
        setSelectedOffer,
        setSelectedDocument,
        fetchRecommendedOffers,
        launchMatching,
        showNotification
      }}
    >
      {children}
    </AppContext.Provider>
  );
};

export const useApp = () => {
  const context = useContext(AppContext);
  if (!context) {
    throw new Error("useApp must be used within an AppProvider");
  }
  return context;
};
