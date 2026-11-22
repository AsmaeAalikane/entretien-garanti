import React, { createContext, useContext, useState, useEffect } from 'react';
import { emptyData, demoData } from '../data/initialData';

const AppContext = createContext();

export const AppProvider = ({ children }) => {
  // Navigation state
  const [currentPage, setCurrentPage] = useState('home');
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  
  // Mode toggle: allows switching between Initial/Empty (0 & blank as requested by user) and Demo (Screenshots data)
  const [isDemoMode, setIsDemoMode] = useState(false);

  // Application Data States
  const [userData, setUserData] = useState(emptyData.user);
  const [kpis, setKpis] = useState(emptyData.kpis);
  const [chartData, setChartData] = useState(emptyData.chartData);
  const [applications, setApplications] = useState(emptyData.applications);
  const [offers, setOffers] = useState(emptyData.offers);
  const [documents, setDocuments] = useState(emptyData.documents);
  const [extractedCv, setExtractedCv] = useState(emptyData.extractedCv);
  const [selectedOffer, setSelectedOffer] = useState(null);
  const [selectedDocument, setSelectedDocument] = useState(null);

  // Toast / alert banner state
  const [notification, setNotification] = useState(null);

  // Apply demo or empty data when isDemoMode changes
  const applyDataMode = (useDemo) => {
    const source = useDemo ? demoData : emptyData;
    setUserData(source.user);
    setKpis(source.kpis);
    setChartData(source.chartData);
    setApplications(source.applications);
    setOffers(source.offers);
    setDocuments(source.documents);
    setExtractedCv(source.extractedCv);
    if (source.offers && source.offers.length > 0) {
      setSelectedOffer(source.offers[0]);
    } else {
      setSelectedOffer(null);
    }
    if (source.documents && source.documents.length > 0) {
      setSelectedDocument(source.documents[0]);
    } else {
      setSelectedDocument(null);
    }
  };

  const toggleDemoMode = () => {
    const nextMode = !isDemoMode;
    setIsDemoMode(nextMode);
    applyDataMode(nextMode);
    showNotification(
      nextMode 
        ? "Mode Démonstration activé (données de référence des 9 captures d'écran)." 
        : "Mode Initial activé (champs vides & zéros comme demandé pour le début du projet).",
      "info"
    );
  };

  const showNotification = (message, type = 'info') => {
    setNotification({ message, type });
    setTimeout(() => {
      setNotification(null);
    }, 4000);
  };

  const navigateTo = (page) => {
    // If navigating to an authenticated page while unauthenticated
    const authPages = ['dashboard', 'profile', 'upload_cv', 'offers', 'history', 'documents'];
    if (authPages.includes(page) && !isAuthenticated) {
      setCurrentPage('login');
      showNotification("Veuillez vous connecter pour accéder à cet espace.", "warning");
      return;
    }
    setCurrentPage(page);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const login = (email, password) => {
    // Basic verification and demo account support
    setIsAuthenticated(true);
    // If logging in with demo account or when empty, we can set user name
    if (!userData.name) {
      setUserData(prev => ({
        ...prev,
        email: email || "salma.elmansouri@email.ma",
        name: "Salma El Mansouri",
        avatar: "/assets/salma_avatar.png"
      }));
    }
    showNotification("Connexion réussie ! Bienvenue sur votre espace candidat.", "success");
    setCurrentPage('dashboard');
  };

  const signup = (formData) => {
    setIsAuthenticated(true);
    setUserData(prev => ({
      ...prev,
      name: formData.fullName || "Salma El Mansouri",
      email: formData.email || "salma.elmansouri@email.ma",
      avatar: "/assets/salma_avatar.png"
    }));
    showNotification("Compte créé avec succès ! Importez votre CV pour commencer.", "success");
    setCurrentPage('upload_cv');
  };

  const logout = () => {
    setIsAuthenticated(false);
    setCurrentPage('home');
    showNotification("Vous avez été déconnecté avec succès.", "info");
  };

  const updateProfile = (updatedFields) => {
    setUserData(prev => {
      const merged = { ...prev, ...updatedFields };
      // Dynamically calculate completion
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
    showNotification("Modifications du profil enregistrées !", "success");
  };

  const uploadCvSimulate = (filename = "cv_salma_elmansouri.pdf") => {
    // Populates extracted preview
    const extracted = {
      personal: userData.name ? `${userData.name} · ${userData.location || "Casablanca, Maroc"}` : "Salma El Mansouri · Casablanca, Maroc",
      experiences: "Data Analyst Junior · Atlas Data Lab · 2024—2026",
      education: "Master Data Science · Université Hassan II · 2024",
      skills: ["Python", "SQL", "Power BI"],
      languages: "Français, anglais, arabe · Google Data Analytics"
    };
    setExtractedCv(extracted);
    showNotification("CV importé et analysé avec succès par l'IA !", "success");
  };

  const confirmAndSaveExtractedCv = () => {
    if (extractedCv) {
      setUserData(prev => ({
        ...prev,
        skills: Array.from(new Set([...prev.skills, ...extractedCv.skills])),
        completionPercentage: 86
      }));
    }
    showNotification("Données extraites confirmées et profil mis à jour !", "success");
    setCurrentPage('profile');
  };

  const prepareApplication = (offer) => {
    const newDoc = {
      id: Date.now(),
      title: "Lettre de motivation",
      badge: "IA",
      type: "cover_letter",
      company: offer.company,
      position: offer.title,
      date: "Aujourd'hui",
      fullDate: new Date().toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' }),
      selected: true,
      content: `À l'attention du Responsable Recrutement de ${offer.company},

Je souhaite vous proposer ma candidature pour le poste de ${offer.title}.

Mon parcours en analyse de données et ma maîtrise technique (${offer.skills.join(', ')}) correspondent directement aux défis décrits dans votre offre.

Je serais ravie d'échanger prochainement avec vous.

Cordialement,
${userData.name || 'Salma El Mansouri'}`
    };

    setDocuments(prev => [newDoc, ...prev]);
    setSelectedDocument(newDoc);
    showNotification(`Dossier préparé pour l'offre ${offer.title} chez ${offer.company} !`, "success");
    setCurrentPage('documents');
  };

  const updateDocumentContent = (docId, newContent) => {
    setDocuments(prev => prev.map(doc => doc.id === docId ? { ...doc, content: newContent } : doc));
    if (selectedDocument && selectedDocument.id === docId) {
      setSelectedDocument(prev => ({ ...prev, content: newContent }));
    }
    showNotification("Modifications du document enregistrées.", "success");
  };

  return (
    <AppContext.Provider
      value={{
        currentPage,
        isAuthenticated,
        isDemoMode,
        userData,
        kpis,
        chartData,
        applications,
        offers,
        documents,
        extractedCv,
        selectedOffer,
        selectedDocument,
        notification,
        navigateTo,
        login,
        signup,
        logout,
        toggleDemoMode,
        updateProfile,
        uploadCvSimulate,
        confirmAndSaveExtractedCv,
        prepareApplication,
        updateDocumentContent,
        setSelectedOffer,
        setSelectedDocument,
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
