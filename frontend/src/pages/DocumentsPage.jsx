import React, { useEffect, useMemo, useState } from 'react';
import { useApp } from '../context/AppContext';
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileDown,
  FileText,
  Loader2,
  RotateCcw,
  Save,
  ShieldCheck,
  Sparkles,
  User,
  WifiOff,
} from 'lucide-react';
import { serviceDocuments } from '../services/documentsService.js';
import {
  LIMITE_CONTENU_EXPORT,
  calculerStatutDocument,
  comparerLignesTexte,
  detecterCompetencesAbsentes,
  nombreDeMots,
  preparerExportDocument,
} from '../services/documentsUtils.js';
import { statutDepuisValeur } from '../services/statutsCandidature.js';

const CARTE = 'bg-white rounded-2xl border border-[#D8E2F0] shadow-card';
const FOCUS = 'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#6655F5] focus-visible:ring-offset-2';
const BOUTON_PRINCIPAL = `flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-[#0E1E38] hover:bg-[#19365F] text-white text-xs font-bold transition disabled:opacity-40 disabled:cursor-not-allowed ${FOCUS}`;
const BOUTON_SECONDAIRE = `flex items-center justify-center gap-2 px-4 py-2.5 border border-[#D8E2F0] rounded-xl text-xs font-semibold text-[#142746] hover:bg-gray-50 transition disabled:opacity-40 disabled:cursor-not-allowed ${FOCUS}`;

function cleLocale(idCandidature, typeDocument) {
  return `eg_document_${typeDocument}_${idCandidature}`;
}

function lireSauvegardeLocale(idCandidature, typeDocument) {
  try {
    const valeur = localStorage.getItem(cleLocale(idCandidature, typeDocument));
    return valeur ? JSON.parse(valeur) : null;
  } catch {
    return null;
  }
}

export default function DocumentsPage() {
  const {
    token,
    isAuthChecking,
    isDemoMode,
    userData,
    documents,
    applications,
    navigateTo,
    registerUnsavedGuard,
    logout,
    showNotification,
  } = useApp();

  const [etatListe, setEtatListe] = useState('chargement');
  const [messageListe, setMessageListe] = useState('');
  const [candidatures, setCandidatures] = useState([]);
  const [candidatureSelectionnee, setCandidatureSelectionnee] = useState(null);
  const [onglet, setOnglet] = useState('lettre');
  const [etatDocument, setEtatDocument] = useState('chargement');
  const [messageDocument, setMessageDocument] = useState('');
  const [texteEditeur, setTexteEditeur] = useState('');
  const [texteSauvegarde, setTexteSauvegarde] = useState('');
  const [texteGenere, setTexteGenere] = useState('');
  const [valide, setValide] = useState(false);
  const [enCours, setEnCours] = useState(false);
  const [telechargementEnCours, setTelechargementEnCours] = useState(false);

  const sessionExpiree = () => {
    logout();
    navigateTo('login');
    showNotification('Votre session a expiré. Veuillez vous reconnecter.', 'warning');
  };

  useEffect(() => {
    if (isAuthChecking) return undefined;
    let actif = true;

    if (isDemoMode) {
      const source = (applications && applications.length > 0
        ? applications
        : [
            { id: 1, company: 'Capgemini', position: 'Data Analyst', matchScore: 92, status: 'Entretien obtenu' },
            { id: 2, company: 'Orange Maroc', position: 'Data Scientist', matchScore: 87, status: 'En attente' },
          ]);
      setCandidatures(source.map((ligne) => ({
        id: ligne.id,
        titre: ligne.position,
        entreprise: ligne.company,
        ville: ligne.location || '',
        score: Math.round(Number(ligne.matchScore) || 0),
        statut: ligne.status === 'Entretien obtenu'
          ? 'ENTRETIEN'
          : ligne.status === 'Refusée'
            ? 'REFUS'
            : 'POSTULEE',
      })));
      setEtatListe('pret');
      return () => {
        actif = false;
      };
    }

    if (!token) {
      sessionExpiree();
      return undefined;
    }

    setEtatListe('chargement');
    serviceDocuments
      .listerCandidatures(token, { limit: 100, offset: 0, ordre: 'recent' })
      .then((resultat) => {
        if (!actif) return;
        setCandidatures(resultat.candidatures);
        setEtatListe('pret');
      })
      .catch((erreur) => {
        if (!actif) return;
        if (erreur.status === 401) {
          sessionExpiree();
          return;
        }
        setMessageListe(erreur.message);
        setEtatListe('erreur');
      });
    return () => {
      actif = false;
    };
  }, [token, isAuthChecking, isDemoMode]);

  useEffect(() => {
    if (candidatures.length === 0) {
      setCandidatureSelectionnee(null);
      return;
    }
    if (!candidatureSelectionnee || !candidatures.some((item) => item.id === candidatureSelectionnee.id)) {
      setCandidatureSelectionnee(candidatures[0]);
    }
  }, [candidatures, candidatureSelectionnee]);

  const chargerDocument = async (candidature, typeDocument = onglet) => {
    if (!candidature) return;
    setEtatDocument('chargement');
    setMessageDocument('');

    try {
      let contenuGenere = '';
      if (typeDocument === 'cv') {
        const resultat = await serviceDocuments.lireCvMock(candidature.id, candidature);
        contenuGenere = resultat.contenu;
      } else if (isDemoMode) {
        const documentLettre = (documents || []).find((document) =>
          document.type === 'cover_letter' &&
          document.company?.toLowerCase() === candidature.entreprise?.toLowerCase()
        );
        contenuGenere = documentLettre?.content || '';
      } else {
        if (!token) throw new Error('Jeton d’authentification manquant.');
        const detail = await serviceDocuments.lireCandidature(token, candidature.id);
        contenuGenere = detail.lettreMotivation || '';
      }

      const sauvegarde = lireSauvegardeLocale(candidature.id, typeDocument);
      const contenuSauvegarde = typeof sauvegarde?.texte === 'string'
        ? sauvegarde.texte
        : contenuGenere;
      setTexteGenere(contenuGenere);
      setTexteSauvegarde(contenuSauvegarde);
      setTexteEditeur(contenuSauvegarde);
      setValide(Boolean(sauvegarde?.valide));
      setEtatDocument(contenuGenere ? 'pret' : 'vide');
    } catch (erreur) {
      if (erreur.status === 401) {
        sessionExpiree();
        return;
      }
      setMessageDocument(erreur.message || 'Impossible de charger ce document.');
      setEtatDocument('erreur');
    }
  };

  useEffect(() => {
    if (candidatureSelectionnee) {
      chargerDocument(candidatureSelectionnee, onglet);
    }
  }, [candidatureSelectionnee, onglet, isDemoMode, token]);

  const modificationsNonSauvegardees =
    candidatureSelectionnee &&
    texteEditeur !== texteSauvegarde &&
    texteEditeur.length > 0;

  useEffect(() => {
    const quitter = (evenement) => {
      if (!modificationsNonSauvegardees) return undefined;
      evenement.preventDefault();
      evenement.returnValue = '';
    };
    window.addEventListener('beforeunload', quitter);
    return () => window.removeEventListener('beforeunload', quitter);
  }, [modificationsNonSauvegardees]);

  useEffect(() => {
    if (!registerUnsavedGuard) return undefined;
    registerUnsavedGuard(() =>
      modificationsNonSauvegardees
        ? 'Vous avez des modifications non enregistrées. Quitter quand même cette page ?'
        : null
    );
    return () => registerUnsavedGuard(null);
  }, [modificationsNonSauvegardees, registerUnsavedGuard]);

  const statutDocument = calculerStatutDocument({
    texteEditeur,
    texteSauvegarde,
    texteGenere,
    valide,
  });

  const diff = useMemo(
    () => comparerLignesTexte(texteGenere, texteEditeur),
    [texteGenere, texteEditeur]
  );
  const verificationProfil = useMemo(
    () => detecterCompetencesAbsentes(texteEditeur, userData?.skills),
    [texteEditeur, userData?.skills]
  );

  const contenuInvalide =
    texteEditeur.trim().length === 0 ||
    texteEditeur.length > LIMITE_CONTENU_EXPORT;
  const telechargementDesactive =
    !candidatureSelectionnee || contenuInvalide || telechargementEnCours;

  const choisirCandidature = (candidature) => {
    if (modificationsNonSauvegardees && !window.confirm('Vous avez des modifications non enregistrées. Changer de candidature ?')) {
      return;
    }
    setCandidatureSelectionnee(candidature);
  };

  const changerOnglet = (nouvelOnglet) => {
    if (modificationsNonSauvegardees && !window.confirm('Vous avez des modifications non enregistrées. Changer de document ?')) {
      return;
    }
    setOnglet(nouvelOnglet);
  };

  const enregistrer = async () => {
    if (!candidatureSelectionnee || contenuInvalide) return;
    setEnCours(true);
    try {
      await serviceDocuments.enregistrerLettreMock(candidatureSelectionnee.id, texteEditeur);
      const donnees = { texte: texteEditeur, valide: false, sauvegardeLe: new Date().toISOString() };
      localStorage.setItem(cleLocale(candidatureSelectionnee.id, onglet), JSON.stringify(donnees));
      setTexteSauvegarde(texteEditeur);
      setValide(false);
      showNotification('Enregistré localement (démo). Le serveur n’a pas été modifié.', 'success');
    } finally {
      setEnCours(false);
    }
  };

  const annuler = () => {
    setTexteEditeur(texteSauvegarde);
    showNotification('Modifications annulées : retour à la version enregistrée.', 'info');
  };

  const regenerer = async () => {
    if (!candidatureSelectionnee) return;
    if (modificationsNonSauvegardees &&
      !window.confirm('Le texte a été modifié. Régénérer remplacera vos modifications. Continuer ?')) {
      return;
    }
    setEnCours(true);
    try {
      let resultat;
      if (onglet === 'cv') {
        resultat = await serviceDocuments.lireCvMock(candidatureSelectionnee.id, candidatureSelectionnee);
      } else {
        resultat = await serviceDocuments.regenererLettreMock(candidatureSelectionnee.id);
      }
      const nouveauTexte = onglet === 'cv' ? resultat.contenu : resultat.lettreMotivation;
      setTexteGenere(nouveauTexte);
      setTexteEditeur(nouveauTexte);
      setValide(false);
      setEtatDocument('pret');
      showNotification('Régénération simulée (backend non disponible).', 'warning');
    } finally {
      setEnCours(false);
    }
  };

  const valider = async () => {
    if (!candidatureSelectionnee || contenuInvalide) return;
    setEnCours(true);
    try {
      await serviceDocuments.validerDocumentMock(candidatureSelectionnee.id, onglet);
      const donnees = { texte: texteEditeur, valide: true, sauvegardeLe: new Date().toISOString() };
      localStorage.setItem(cleLocale(candidatureSelectionnee.id, onglet), JSON.stringify(donnees));
      setTexteSauvegarde(texteEditeur);
      setValide(true);
      showNotification('Validation simulée (backend non disponible).', 'warning');
    } finally {
      setEnCours(false);
    }
  };

  const telecharger = async (format) => {
    if (telechargementDesactive) {
      showNotification(
        texteEditeur.trim().length === 0
          ? 'Le texte est vide : ajoutez du contenu avant de télécharger.'
          : 'Le texte dépasse la limite de 50 000 caractères.',
        'warning'
      );
      return;
    }

    setTelechargementEnCours(true);
    try {
      const titre = onglet === 'lettre'
        ? `Lettre - ${candidatureSelectionnee.entreprise} - ${candidatureSelectionnee.titre}`
        : `CV adapte - ${candidatureSelectionnee.entreprise} - ${candidatureSelectionnee.titre}`;
      const demande = preparerExportDocument({ contenu: texteEditeur, titre, format });
      if (!demande.format || !demande.contenu) throw new Error('Données d’export invalides.');
      const { blob, filename } = await serviceDocuments.exporterDocument(token, demande);
      const url = URL.createObjectURL(blob);
      const lien = document.createElement('a');
      lien.href = url;
      lien.download = filename;
      document.body.appendChild(lien);
      lien.click();
      lien.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      showNotification(`Téléchargement prêt : ${filename}`, 'success');
    } catch (erreur) {
      showNotification(
        erreur.status === 401
          ? 'Votre session a expiré. Veuillez vous reconnecter.'
          : erreur.status === 422
            ? 'Données d’export invalides (contenu ou format incorrect).'
            : erreur.status === 0
              ? 'Impossible de contacter le serveur pour l’export.'
              : erreur.message || 'L’export du document a échoué.',
        'warning'
      );
    } finally {
      setTelechargementEnCours(false);
    }
  };

  const nombreCaracteres = texteEditeur.length;
  const nombreMots = nombreDeMots(texteEditeur);

  return (
    <div className="flex-1 min-h-screen bg-[#F6F8FC]">
      <header className="h-20 bg-white border-b border-[#D8E2F0] px-4 sm:px-8 flex items-center justify-between sticky top-0 z-30">
        <button type="button" onClick={() => navigateTo('dashboard')} className={`flex items-center gap-3 rounded-xl ${FOCUS}`}>
          <span className="w-10 h-10 rounded-xl bg-[#0E1E38] flex items-center justify-center text-white font-extrabold text-sm">EG</span>
          <span className="hidden sm:block text-left">
            <span className="block font-bold text-base text-[#142746]">Entretien Garanti</span>
            <span className="block text-xs text-[#657895]">Espace candidat</span>
          </span>
        </button>
        <button type="button" onClick={() => navigateTo('profile')} className={BOUTON_SECONDAIRE}>
          <User className="w-4 h-4" aria-hidden="true" />
          <span>Mon profil</span>
        </button>
      </header>

      <main className="p-4 sm:p-8 max-w-7xl mx-auto w-full space-y-6">
        <div>
          <p className="text-xs font-bold uppercase tracking-wider text-[#6655F5] mb-2">ESPACE DE RÉVISION</p>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-[#142746]">Mes documents générés</h1>
        </div>

        <div role="status" className="flex items-start gap-3 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-amber-900">
          <AlertTriangle className="w-5 h-5 shrink-0 mt-0.5" aria-hidden="true" />
          <p className="text-xs font-semibold">Document généré par IA : relisez-le et corrigez-le avant de l’utiliser</p>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          <aside className={`${CARTE} lg:col-span-3 p-4 sm:p-5`}>
            <div className="flex items-center justify-between pb-3 border-b border-[#D8E2F0]">
              <h2 className="text-sm font-bold text-[#142746]">Candidatures</h2>
              <span className="text-[11px] px-2 py-1 rounded-full bg-[#EAF0FF] text-[#6655F5]">{candidatures.length}</span>
            </div>

            {etatListe === 'chargement' && (
              <div className="py-10 text-center text-xs text-[#657895] flex items-center justify-center gap-2">
                <Loader2 className="w-4 h-4 animate-spin" /> Chargement des candidatures…
              </div>
            )}
            {etatListe === 'erreur' && (
              <div className="mt-4 rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-700">
                <div className="flex gap-2"><WifiOff className="w-4 h-4" /><span>{messageListe}</span></div>
              </div>
            )}
            {etatListe === 'pret' && candidatures.length === 0 && (
              <p className="py-8 text-center text-xs text-[#657895]">Aucune candidature disponible.</p>
            )}
            {etatListe === 'pret' && candidatures.length > 0 && (
              <div className="mt-3 space-y-2">
                {candidatures.map((candidature) => {
                  const selectionnee = candidatureSelectionnee?.id === candidature.id;
                  const statut = statutDepuisValeur(candidature.statut);
                  return (
                    <button
                      type="button"
                      key={candidature.id}
                      onClick={() => choisirCandidature(candidature)}
                      className={`w-full text-left p-3.5 rounded-xl border transition ${selectionnee ? 'bg-[#EAF0FF] border-[#D8D4FD] ring-1 ring-[#6655F5]/30' : 'border-[#D8E2F0] hover:bg-gray-50'} ${FOCUS}`}
                    >
                      <p className="text-xs font-bold text-[#142746] truncate">{candidature.titre}</p>
                      <p className="text-[11px] text-[#657895] truncate">{candidature.entreprise}</p>
                      <div className="mt-2 flex items-center justify-between gap-2">
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-white text-[#142746]">{candidature.score}%</span>
                        <span className={`text-[10px] px-2 py-0.5 rounded-full ${statut.badge}`}>{statut.libelle}</span>
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </aside>

          <section className={`${CARTE} lg:col-span-9 overflow-hidden`}>
            {candidatureSelectionnee ? (
              <>
                <div className="px-4 sm:px-6 pt-4 border-b border-[#D8E2F0]">
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <div>
                      <p className="text-sm font-bold text-[#142746]">{candidatureSelectionnee.titre}</p>
                      <p className="text-xs text-[#657895]">{candidatureSelectionnee.entreprise}</p>
                    </div>
                    <span className={`self-start sm:self-auto text-[11px] px-3 py-1 rounded-full font-bold ${
                      statutDocument === 'Validé'
                        ? 'bg-emerald-100 text-emerald-700'
                        : statutDocument === 'Modifié'
                          ? 'bg-amber-100 text-amber-800'
                          : 'bg-[#EAF0FF] text-[#142F59]'
                    }`}>
                      {statutDocument}
                    </span>
                  </div>
                  <div role="tablist" aria-label="Documents" className="mt-4 flex gap-5">
                    {[
                      ['lettre', 'Lettre de motivation'],
                      ['cv', 'CV adapté'],
                    ].map(([valeur, libelle]) => (
                      <button
                        type="button"
                        role="tab"
                        aria-selected={onglet === valeur}
                        key={valeur}
                        onClick={() => changerOnglet(valeur)}
                        className={`pb-3 border-b-2 text-xs font-bold ${onglet === valeur ? 'border-[#6655F5] text-[#6655F5]' : 'border-transparent text-[#657895]'} ${FOCUS}`}
                      >
                        {libelle}
                      </button>
                    ))}
                  </div>
                </div>

                {onglet === 'cv' && (
                  <div className="mx-4 sm:mx-6 mt-4 rounded-xl border border-[#D8D4FD] bg-[#F0EEFF] px-4 py-3 text-xs text-[#5748C7]">
                    CV adapté entièrement simulé : aucune donnée CV adaptée n’est enregistrée sur le serveur.
                  </div>
                )}

                {etatDocument === 'chargement' && (
                  <div className="p-12 text-center text-xs text-[#657895] flex items-center justify-center gap-2">
                    <Loader2 className="w-4 h-4 animate-spin" /> Chargement du document…
                  </div>
                )}
                {etatDocument === 'erreur' && (
                  <div className="m-6 rounded-xl bg-red-50 border border-red-200 p-4 text-xs text-red-700">
                    {messageDocument}
                  </div>
                )}
                {etatDocument === 'vide' && onglet === 'lettre' && (
                  <div className="m-6 rounded-2xl border border-dashed border-[#D8E2F0] p-10 text-center">
                    <FileText className="w-10 h-10 mx-auto text-[#94A3B8]" aria-hidden="true" />
                    <p className="mt-3 text-sm font-bold text-[#142746]">Aucune lettre générée pour cette candidature</p>
                    <button type="button" onClick={regenerer} className={`${BOUTON_PRINCIPAL} mx-auto mt-4`}>
                      <Sparkles className="w-4 h-4" /> Régénérer
                    </button>
                    <p className="mt-2 text-[11px] text-[#657895]">Régénération simulée (backend non disponible).</p>
                  </div>
                )}
                {etatDocument === 'pret' && (
                  <div className="grid grid-cols-1 xl:grid-cols-2">
                    <div className="p-4 sm:p-6 border-b xl:border-b-0 xl:border-r border-[#D8E2F0] space-y-4">
                      <div className="flex items-center justify-between">
                        <h2 className="text-xs font-bold uppercase tracking-wider text-[#142746]">Éditeur</h2>
                        <span className="text-[11px] text-[#657895]">{nombreMots} mots · {nombreCaracteres} caractères</span>
                      </div>
                      <label htmlFor="texte-document" className="sr-only">Texte du document</label>
                      <textarea
                        id="texte-document"
                        rows={16}
                        value={texteEditeur}
                        onChange={(evenement) => setTexteEditeur(evenement.target.value)}
                        className="w-full text-xs p-3.5 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] focus:ring-2 focus:ring-[#EAF0FF] outline-none text-[#142746] leading-relaxed resize-y"
                      />
                      {texteEditeur.trim().length === 0 && (
                        <p className="text-xs font-semibold text-red-700">Le texte est vide : ajoutez du contenu avant de télécharger.</p>
                      )}
                      {nombreCaracteres > LIMITE_CONTENU_EXPORT && (
                        <p className="text-xs font-semibold text-red-700">
                          Le texte dépasse la limite de 50 000 caractères ({nombreCaracteres}/50 000).
                        </p>
                      )}

                      <div className="flex flex-wrap gap-2">
                        <button type="button" onClick={enregistrer} disabled={enCours || contenuInvalide} className={BOUTON_PRINCIPAL}>
                          <Save className="w-4 h-4" /> Enregistrer
                        </button>
                        <button type="button" onClick={annuler} disabled={enCours} className={BOUTON_SECONDAIRE}>
                          <RotateCcw className="w-4 h-4" /> Annuler les modifications
                        </button>
                        <button type="button" onClick={regenerer} disabled={enCours} className={BOUTON_SECONDAIRE}>
                          <Sparkles className="w-4 h-4" /> Régénérer
                        </button>
                        <button type="button" onClick={valider} disabled={enCours || contenuInvalide} className={BOUTON_SECONDAIRE}>
                          <CheckCircle2 className="w-4 h-4" /> Valider
                        </button>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {sauvegardeLocaleAffiche(candidatureSelectionnee.id, onglet) && (
                          <span className="text-[10px] px-2 py-1 rounded-full bg-amber-100 text-amber-800">Enregistré localement (démo)</span>
                        )}
                        {valide && (
                          <span className="text-[10px] px-2 py-1 rounded-full bg-[#F0EEFF] text-[#5748C7]">Validé · Simulé (backend non disponible)</span>
                        )}
                      </div>
                    </div>

                    <div className="p-4 sm:p-6 space-y-5">
                      <div>
                        <h2 className="text-xs font-bold uppercase tracking-wider text-[#142746] mb-3">Aperçu</h2>
                        <article className="bg-[#FAFBFD] border border-[#D8E2F0] rounded-xl p-5 min-h-72">
                          <div className="border-b border-[#D8E2F0] pb-3 mb-4">
                            <p className="text-sm font-bold">{userData?.name || 'Candidat'}</p>
                            <p className="text-[11px] text-[#657895]">{userData?.title || ''}</p>
                          </div>
                          <div className="whitespace-pre-wrap text-xs text-[#142746] leading-relaxed">
                            {texteEditeur}
                          </div>
                        </article>
                      </div>

                      <div>
                        <h3 className="text-xs font-bold text-[#142746] mb-2">Modifications par rapport à la version générée</h3>
                        <div className="max-h-40 overflow-auto rounded-xl border border-[#D8E2F0] bg-white p-2">
                          {diff.every((ligne) => ligne.type === 'inchange') ? (
                            <p className="text-[11px] text-[#657895] p-2">Aucune modification détectée.</p>
                          ) : (
                            diff.map((ligne, index) => (
                              <p
                                key={`${ligne.type}-${index}`}
                                className={`text-[11px] px-2 py-1 rounded ${
                                  ligne.type === 'ajoute'
                                    ? 'bg-emerald-50 text-emerald-800'
                                    : ligne.type === 'supprime'
                                      ? 'bg-red-50 text-red-700'
                                      : 'text-[#657895]'
                                }`}
                              >
                                {ligne.type === 'ajoute' ? '+ ' : ligne.type === 'supprime' ? '- ' : '  '}
                                {ligne.texte || '(ligne vide)'}
                              </p>
                            ))
                          )}
                        </div>
                      </div>

                      <div className="rounded-xl border border-[#D8D4FD] bg-[#F0EEFF] p-4">
                        <div className="flex items-center gap-2">
                          <ShieldCheck className="w-4 h-4 text-[#6655F5]" />
                          <h3 className="text-xs font-bold text-[#142746]">Vérification indicative</h3>
                        </div>
                        <p className="mt-2 text-[11px] leading-relaxed text-[#657895]">
                          Compare le texte aux compétences disponibles dans votre profil. Cet indicatif ne bloque aucune action.
                        </p>
                        {!verificationProfil.disponibles ? (
                          <p className="mt-2 text-xs font-semibold text-amber-800">
                            Compétences du profil indisponibles, vérification impossible
                          </p>
                        ) : verificationProfil.absentes.length > 0 ? (
                          <div className="mt-2">
                            <p className="text-xs font-semibold text-amber-800">Compétences techniques absentes du profil :</p>
                            <p className="text-[11px] text-amber-900 mt-1">{verificationProfil.absentes.join(', ')}</p>
                          </div>
                        ) : (
                          <p className="mt-2 text-xs font-semibold text-emerald-700">
                            Aucune compétence technique connue citée en dehors du profil.
                          </p>
                        )}
                      </div>
                    </div>
                  </div>
                )}
              </>
            ) : (
              <div className="p-12 text-center">
                <FileText className="w-12 h-12 mx-auto text-[#94A3B8]" />
                <p className="mt-3 text-sm text-[#657895]">Sélectionnez une candidature pour ouvrir ses documents.</p>
              </div>
            )}
          </section>
        </div>

        <div className="bg-[#0E1E38] text-white rounded-2xl p-5 sm:p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <p className="text-sm font-bold">Télécharger le document</p>
            <p className="text-[11px] text-[#AAB7CA] mt-1">
              Le texte exporté est celui de l’éditeur, même avant enregistrement.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => telecharger('pdf')} disabled={telechargementDesactive} className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-white text-[#0E1E38] text-xs font-bold disabled:opacity-40">
              <Download className="w-4 h-4" /> PDF
            </button>
            <button type="button" onClick={() => telecharger('docx')} disabled={telechargementDesactive} className="flex items-center gap-2 px-4 py-2.5 rounded-xl border border-white/40 text-white text-xs font-bold disabled:opacity-40">
              <FileDown className="w-4 h-4" /> Word
            </button>
          </div>
        </div>
      </main>
    </div>
  );
}

function sauvegardeLocaleAffiche(idCandidature, typeDocument) {
  return Boolean(lireSauvegardeLocale(idCandidature, typeDocument));
}
