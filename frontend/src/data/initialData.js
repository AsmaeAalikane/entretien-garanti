// Initial data models for Entretien Garanti

export const emptyData = {
  user: {
    name: "",
    email: "",
    phone: "",
    location: "",
    title: "",
    bio: "",
    objective: "",
    completionPercentage: 0,
    avatar: "/assets/avatar.png",
    experiences: [],
    education: [],
    skills: [],
    preferences: {
      contract: "",
      location: "",
      mode: ""
    }
  },
  kpis: {
    totalApplications: 0,
    sentApplications: 0,
    responsesReceived: 0,
    interviewsObtained: 0,
    refusedApplications: 0,
    monthlyEvolution: "+0 ce mois-ci",
    sentRate: "0% du total",
    responseEvolution: "+0 cette semaine",
    interviewTarget: "Objectif : 5 ce mois-ci"
  },
  chartData: [
    { month: "Juin", candidatures: 0, reponses: 0 },
    { month: "Juil.", candidatures: 0, reponses: 0 },
    { month: "Août", candidatures: 0, reponses: 0 },
    { month: "Sept.", candidatures: 0, reponses: 0 },
    { month: "Oct.", candidatures: 0, reponses: 0 },
    { month: "Nov.", candidatures: 0, reponses: 0 },
  ],
  applications: [],
  offers: [],
  documents: [],
  extractedCv: null,
};

export const demoData = {
  user: {
    name: "Salma El Mansouri",
    email: "salma.elmansouri@email.ma",
    phone: "+212 6 45 78 21 09",
    location: "Casablanca, Maroc",
    title: "Data Analyst Junior",
    bio: "Analyste junior orientée données, curieuse et rigoureuse, je souhaite contribuer à des projets à impact avec Python, SQL et la visualisation.",
    objective: "Évoluer vers un poste de Data Analyst ou BI Analyst.",
    completionPercentage: 86,
    avatar: "/assets/salma_avatar.png",
    experiences: [
      {
        id: 1,
        title: "Data Analyst Junior",
        company: "Atlas Data Lab",
        period: "Jan. 2024 — Aujourd'hui",
        location: "Casablanca",
        description: "Analyse de données commerciales, tableaux de bord Power BI et automatisation de rapports SQL."
      },
      {
        id: 2,
        title: "Master Data Science",
        company: "Université Hassan II",
        period: "2022 — 2024",
        location: "Casablanca",
        description: "Spécialisation en modélisation statistique, Machine Learning et Business Intelligence."
      }
    ],
    education: [
      {
        degree: "Master Data Science",
        institution: "Université Hassan II",
        year: "2022 — 2024",
        location: "Casablanca"
      }
    ],
    skills: ["Python", "SQL", "Power BI", "Pandas", "Communication"],
    preferences: {
      contract: "CDI ou stage",
      location: "Casablanca, Rabat",
      mode: "hybride"
    }
  },
  kpis: {
    totalApplications: 24,
    sentApplications: 18,
    responsesReceived: 7,
    interviewsObtained: 3,
    refusedApplications: 4,
    monthlyEvolution: "+4 ce mois-ci",
    sentRate: "75% du total",
    responseEvolution: "+2 cette semaine",
    interviewTarget: "Objectif : 5 ce mois-ci",
    interviewRate: "Taux de 13%",
    refusedNote: "À analyser pour progresser"
  },
  chartData: [
    { month: "Juin", candidatures: 4, reponses: 3 },
    { month: "Juil.", candidatures: 5, reponses: 2 },
    { month: "Août", candidatures: 8, reponses: 4 },
    { month: "Sept.", candidatures: 7, reponses: 5 },
    { month: "Oct.", candidatures: 0, reponses: 0 },
    { month: "Nov.", candidatures: 0, reponses: 0 },
  ],
  applications: [
    {
      id: 1,
      company: "Capgemini",
      companyInitials: "CG",
      location: "Casablanca",
      position: "Data Analyst",
      date: "18 nov. 2026",
      matchScore: 92,
      status: "Entretien obtenu",
      statusType: "interview", // purple
      timeline: [
        { label: "Offre détectée", date: "17 nov. · 09:12", completed: true, type: "check" },
        { label: "Candidature envoyée", date: "18 nov. · 10:45", completed: true, type: "check" },
        { label: "Entretien obtenu", date: "20 nov. · 14:30", completed: true, type: "calendar" }
      ]
    },
    {
      id: 2,
      company: "Orange Maroc",
      companyInitials: "OR",
      location: "Rabat",
      position: "Data Scientist",
      date: "14 nov. 2026",
      matchScore: 87,
      status: "En attente",
      statusType: "pending", // light blue
      timeline: [
        { label: "Offre détectée", date: "13 nov. · 14:20", completed: true, type: "check" },
        { label: "Candidature envoyée", date: "14 nov. · 16:30", completed: true, type: "check" }
      ]
    },
    {
      id: 3,
      company: "Deloitte",
      companyInitials: "D",
      location: "Casablanca",
      position: "Data Engineer",
      date: "9 nov. 2026",
      matchScore: 84,
      status: "Envoyée",
      statusType: "sent", // dark navy
      timeline: [
        { label: "Offre détectée", date: "8 nov. · 11:00", completed: true, type: "check" },
        { label: "Candidature envoyée", date: "9 nov. · 09:15", completed: true, type: "check" }
      ]
    },
    {
      id: 4,
      company: "IBM",
      companyInitials: "IBM",
      location: "Remote",
      position: "AI Engineer",
      date: "2 nov. 2026",
      matchScore: 78,
      status: "Refusée",
      statusType: "refused", // red
      timeline: [
        { label: "Offre détectée", date: "1 nov. · 10:00", completed: true, type: "check" },
        { label: "Candidature envoyée", date: "2 nov. · 11:30", completed: true, type: "check" }
      ]
    }
  ],
  offers: [
    {
      id: 1,
      title: "Data Analyst Junior",
      company: "Capgemini",
      companyInitials: "CG",
      city: "Casablanca",
      contract: "CDI",
      matchScore: 92,
      matchCategory: "Excellent match",
      badgeStyle: "purple",
      description: "Transformez des données métier en analyses actionnables au sein d'une équipe data internationale.",
      skills: ["Python", "SQL", "Power BI"],
      whyMatch: {
        matchingSkillsCount: "4 sur 5",
        progress: 80,
        positiveReason: "Votre expérience en analyse de données et SQL est particulièrement pertinente.",
        improvementArea: "À renforcer : connaissance de Snowflake, non indispensable."
      }
    },
    {
      id: 2,
      title: "Data Scientist",
      company: "Orange Maroc",
      companyInitials: "OR",
      city: "Rabat",
      contract: "CDI",
      matchScore: 85,
      matchCategory: "Bon match",
      badgeStyle: "navy",
      description: "Participez à des projets de modélisation prédictive et de valorisation des données clients.",
      skills: ["Machine learning", "Python", "Statistiques"],
      whyMatch: {
        matchingSkillsCount: "3 sur 5",
        progress: 70,
        positiveReason: "Solide base mathématique et maîtrise de Python reconnue.",
        improvementArea: "À renforcer : déploiement de modèles en production (MLOps)."
      }
    },
    {
      id: 3,
      title: "Business Intelligence Analyst",
      company: "Deloitte",
      companyInitials: "D",
      city: "Marrakech",
      contract: "CDD",
      matchScore: 76,
      matchCategory: "Match modéré",
      badgeStyle: "lightblue",
      description: "Produisez des tableaux de bord décisionnels et accompagnez les équipes conseil.",
      skills: ["Excel", "Tableau", "SQL"],
      whyMatch: {
        matchingSkillsCount: "3 sur 5",
        progress: 60,
        positiveReason: "Expérience pertinente en requêtage SQL et dashboards analytiques.",
        improvementArea: "À renforcer : certifications sur la suite Tableau Desktop."
      }
    }
  ],
  documents: [
    {
      id: 1,
      title: "Lettre de motivation",
      badge: "IA",
      type: "cover_letter",
      company: "Capgemini",
      position: "Data Analyst Junior",
      date: "18 nov. 2026",
      fullDate: "18 novembre 2026",
      selected: true,
      content: `À l'attention de l'équipe recrutement,

Je souhaite vous proposer ma candidature au poste de Data Analyst Junior chez Capgemini. Mon parcours en analyse de données et ma pratique de Python, SQL et Power BI correspondent aux enjeux décrits dans votre offre.

Lors de mes précédents projets, j'ai transformé des jeux de données complexes en tableaux de bord clairs et en recommandations concrètes. Je serais heureuse de mettre cette rigueur analytique au service de vos équipes.

Je reste à votre disposition pour échanger sur ma motivation et sur la manière dont mon profil peut contribuer à vos projets data.

Cordialement,
Salma El Mansouri`
    },
    {
      id: 2,
      title: "CV adapté",
      badge: "IA",
      type: "tailored_cv",
      company: "Capgemini",
      position: "Data Analyst",
      date: "18 nov. 2026",
      fullDate: "18 novembre 2026",
      selected: false,
      content: `CV ADAPTÉ — CANDIDATURE CAPGEMINI
Salma El Mansouri — Data Analyst Junior
Casablanca, Maroc | salma.elmansouri@email.ma | +212 6 45 78 21 09

COMPÉTENCES CLÉS POUR LE POSTE :
• Analyse de données : Python (Pandas, NumPy), SQL (PostgreSQL, MySQL), Power BI, Excel avancé
• Visualisation & Dashboards : KPIs métier, modélisation de données DAX
• Soft skills : Esprit d'équipe, rigueur analytique, communication claire

EXPÉRIENCE :
Data Analyst Junior — Atlas Data Lab (Jan. 2024 — Présent)
• Conception de 12 tableaux de bord automatisés sous Power BI
• Optimisation de requêtes SQL réduisant les temps d'extraction de 40%

FORMATION :
Master Data Science — Université Hassan II (2022 — 2024)`
    },
    {
      id: 3,
      title: "Lettre de motivation",
      badge: "IA",
      type: "cover_letter",
      company: "Orange Maroc",
      position: "Data Scientist",
      date: "14 nov. 2026",
      fullDate: "14 novembre 2026",
      selected: false,
      content: `À l'attention du Responsable Recrutement Data,

Passionnée par l'exploitation des données et les modèles statistiques, je vous adresse ma candidature pour le poste de Data Scientist chez Orange Maroc.

Ma formation universitaire en Data Science combinée à ma pratique des algorithmes d'apprentissage supervisé me permet de m'adapter rapidement à vos problématiques de fidélisation et d'optimisation d'expérience client.

Dans l'attente d'un échange constructif, je vous prie d'agréer mes salutations distinguées.

Salma El Mansouri`
    },
    {
      id: 4,
      title: "CV original",
      badge: null,
      type: "original_cv",
      company: "Version importée",
      position: "",
      date: "Mis à jour le 10 nov. 2026",
      fullDate: "10 novembre 2026",
      selected: false,
      content: `CV ORIGINAL IMPORTÉ
Salma El Mansouri
Étudiante / Diplômée Master Data Science — Casablanca, Maroc
salma.elmansouri@email.ma`
    }
  ],
  extractedCv: {
    personal: "Salma El Mansouri · Casablanca, Maroc",
    experiences: "Data Analyst Junior · Atlas Data Lab · 2024—2026",
    education: "Master Data Science · Université Hassan II · 2024",
    skills: ["Python", "SQL", "Power BI"],
    languages: "Français, anglais, arabe · Google Data Analytics"
  }
};
