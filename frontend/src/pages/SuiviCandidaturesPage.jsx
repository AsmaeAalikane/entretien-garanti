import React, { useEffect, useRef, useState } from 'react';
import { useApp } from '../context/AppContext';
import {
  AlertTriangle,
  Briefcase,
  CalendarCheck,
  ChevronLeft,
  ChevronRight,
  Inbox,
  Loader2,
  RotateCcw,
  Search,
  User,
  WifiOff,
} from 'lucide-react';
import BadgeStatut from '../components/BadgeStatut';
import { serviceCandidatures, TAILLE_PAGE } from '../services/candidaturesService.js';
import {
  STATUTS_CANDIDATURE,
  etapesEntonnoir,
  regleArretActive,
  resumeComplet,
  statutDepuisValeur,
} from '../services/statutsCandidature.js';

const CARTE = 'bg-white rounded-2xl border border-[#D8E2F0] shadow-card';
const CHAMP = 'w-full px-3.5 py-2.5 rounded-xl border border-[#D8E2F0] focus:border-[#6655F5] focus:ring-2 focus:ring-[#EAF0FF] outline-none text-xs text-[#142746] bg-white';
const FOCUS = 'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#6655F5] focus-visible:ring-offset-2';
const BOUTON_PRINCIPAL = `flex items-center justify-center gap-2 px-5 py-3 rounded-xl bg-[#0E1E38] hover:bg-[#19365F] text-white text-xs font-bold transition shadow-sm ${FOCUS}`;
const BOUTON_SECONDAIRE = `flex items-center justify-center gap-2 px-4 py-2.5 border border-[#D8E2F0] rounded-xl text-xs font-semibold text-[#142746] hover:bg-gray-50 transition disabled:opacity-40 disabled:cursor-not-allowed ${FOCUS}`;

function formaterDate(valeur) {
  if (!valeur) return '';
  const date = new Date(valeur);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' });
}

function texteUsage(usage) {
  if (usage.limite === null) return `${usage.utilise} utilisées · illimité`;
  return `${usage.utilise} / ${usage.limite} utilisées · ${usage.restant} restantes`;
}

function pourcentageUsage(usage) {
  if (usage.limite === null || usage.limite === 0) return 0;
  return Math.min(100, Math.round((usage.utilise / usage.limite) * 100));
}

export default function SuiviCandidaturesPage() {
  const { token, isAuthChecking, userData, navigateTo, logout, showNotification } = useApp();

  const [filtreStatut, setFiltreStatut] = useState('');
  const [rechercheSaisie, setRechercheSaisie] = useState('');
  const [recherche, setRecherche] = useState('');
  const [ordre, setOrdre] = useState('recent');
  const [page, setPage] = useState(1);
  const [rechargement, setRechargement] = useState(0);

  const [etat, setEtat] = useState('chargement');
  const [messageErreur, setMessageErreur] = useState('');
  const [donnees, setDonnees] = useState({ total: 0, candidatures: [], resume: resumeComplet() });
  const [idEnCours, setIdEnCours] = useState(null);
  const [abonnement, setAbonnement] = useState(null);
  const [abonnementIndisponible, setAbonnementIndisponible] = useState(false);

  const sessionExpiree = useRef(null);
  sessionExpiree.current = () => {
    logout();
    navigateTo('login');
    showNotification('Votre session a expiré. Veuillez vous reconnecter.', 'warning');
  };

  useEffect(() => {
    const minuterie = setTimeout(() => {
      setRecherche(rechercheSaisie);
      setPage(1);
    }, 300);
    return () => clearTimeout(minuterie);
  }, [rechercheSaisie]);

  useEffect(() => {
    if (isAuthChecking) return undefined;
    if (!token) {
      sessionExpiree.current();
      return undefined;
    }
    let actif = true;
    setEtat('chargement');
    serviceCandidatures
      .listerCandidatures(token, { statut: filtreStatut, recherche, ordre, page })
      .then((resultat) => {
        if (!actif) return;
        setDonnees(resultat);
        setEtat('pret');
      })
      .catch((erreur) => {
        if (!actif) return;
        if (erreur.status === 401) {
          sessionExpiree.current();
          return;
        }
        setMessageErreur(erreur.message);
        setEtat('erreur');
      });
    return () => {
      actif = false;
    };
  }, [token, isAuthChecking, filtreStatut, recherche, ordre, page, rechargement]);

  useEffect(() => {
    if (isAuthChecking || !token) return undefined;
    let actif = true;
    serviceCandidatures
      .lireAbonnement(token)
      .then((resultat) => {
        if (actif) setAbonnement(resultat);
      })
      .catch(() => {
        if (actif) setAbonnementIndisponible(true);
      });
    return () => {
      actif = false;
    };
  }, [token, isAuthChecking]);

  const changerFiltre = (valeur) => {
    setFiltreStatut(valeur);
    setPage(1);
  };

  const changerStatut = async (candidature, nouveauStatut) => {
    if (nouveauStatut === candidature.statut) return;
    const precedent = donnees;
    setIdEnCours(candidature.id);
    setDonnees((actuel) => ({
      ...actuel,
      candidatures: actuel.candidatures.map((element) =>
        element.id === candidature.id ? { ...element, statut: nouveauStatut } : element
      ),
      resume: {
        ...actuel.resume,
        [candidature.statut]: Math.max(0, actuel.resume[candidature.statut] - 1),
        [nouveauStatut]: actuel.resume[nouveauStatut] + 1,
      },
    }));
    try {
      await serviceCandidatures.changerStatut(token, candidature.id, nouveauStatut);
      showNotification(`Statut mis à jour : ${statutDepuisValeur(nouveauStatut).libelle}.`, 'success');
      if (filtreStatut) setRechargement((valeur) => valeur + 1);
    } catch (erreur) {
      setDonnees(precedent);
      if (erreur.status === 401) {
        sessionExpiree.current();
        return;
      }
      showNotification(`Le statut n'a pas pu être modifié : ${erreur.message}`, 'warning');
    } finally {
      setIdEnCours(null);
    }
  };

  const resume = donnees.resume;
  const totalGeneral = STATUTS_CANDIDATURE.reduce((somme, { valeur }) => somme + resume[valeur], 0);
  const nombrePages = Math.max(1, Math.ceil(donnees.total / TAILLE_PAGE));
  const filtresActifs = Boolean(filtreStatut || recherche.trim());
  const premierChargement = etat === 'chargement' && donnees.candidatures.length === 0 && totalGeneral === 0;

  return (
    <div className="flex-1 bg-[#F6F8FC] min-h-screen flex flex-col">

      <header className="h-20 bg-white border-b border-[#D8E2F0] px-4 sm:px-8 flex items-center justify-between sticky top-0 z-30">
        <button
          type="button"
          onClick={() => navigateTo('home')}
          className={`flex items-center gap-3 rounded-xl text-left ${FOCUS}`}
        >
          <span className="w-10 h-10 rounded-xl bg-[#0E1E38] flex items-center justify-center text-white shadow-sm">
            <span className="font-extrabold text-sm">EG</span>
          </span>
          <span className="hidden sm:block">
            <span className="block font-bold text-base text-[#142746]">Entretien Garanti</span>
            <span className="block text-xs text-[#657895]">Espace candidat</span>
          </span>
        </button>

        <div className="flex items-center gap-3">
          <button type="button" onClick={() => navigateTo('profile')} className={BOUTON_SECONDAIRE}>
            <User className="w-4 h-4 text-[#657895]" aria-hidden="true" />
            <span>Mon profil</span>
          </button>
          <img
            src={userData.avatar || '/assets/avatar.png'}
            alt={userData.name ? `Photo de profil de ${userData.name}` : 'Photo de profil'}
            className="w-10 h-10 rounded-full object-cover border border-[#D8E2F0]"
          />
        </div>
      </header>

      <div className="p-4 sm:p-8 max-w-7xl mx-auto w-full space-y-8">

        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <p className="text-xs font-bold uppercase tracking-wider text-[#6655F5] mb-2">
              SUIVI DES CANDIDATURES
            </p>
            <h1 className="text-2xl sm:text-3xl font-extrabold text-[#142746] tracking-tight">
              Où en sont vos candidatures ?
            </h1>
            <p className="text-sm text-[#657895] mt-1">
              Suivez chaque candidature, de l'envoi jusqu'à l'entretien, et mettez à jour son statut.
            </p>
          </div>
          <button type="button" onClick={() => navigateTo('offers')} className={`${BOUTON_PRINCIPAL} shrink-0 self-start md:self-auto`}>
            <Briefcase className="w-4 h-4" aria-hidden="true" />
            <span>Voir les offres recommandées</span>
          </button>
        </div>

        {regleArretActive(resume) && (
          <div role="status" className="flex items-start gap-3 rounded-2xl p-5 bg-[#EAF0FF] border border-[#D8D4FD]">
            <div className="w-8 h-8 rounded-lg bg-[#6655F5] text-white flex items-center justify-center shrink-0">
              <CalendarCheck className="w-4 h-4" aria-hidden="true" />
            </div>
            <div>
              <p className="text-sm font-bold text-[#142746]">
                Règle d'arrêt : vous avez obtenu au moins un entretien.
              </p>
              <p className="text-xs text-[#142746] mt-1 leading-relaxed">
                Les candidatures automatiques s'arrêtent dès qu'une candidature passe au statut Entretien.
                Ce bandeau indique seulement l'état de vos candidatures.
              </p>
            </div>
          </div>
        )}

        <section aria-label="Nombre de candidatures par statut" className="grid grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-5">
          {STATUTS_CANDIDATURE.map((statut) => (
            <div key={statut.valeur} className={`${CARTE} p-5 sm:p-6`}>
              <div className="mb-3">
                <BadgeStatut valeur={statut.valeur} />
              </div>
              <p className="text-3xl font-extrabold text-[#142746] tracking-tight">{resume[statut.valeur]}</p>
              <p className="text-xs text-[#657895] font-semibold mt-2">
                {totalGeneral === 0 ? 'Aucune candidature' : `${Math.round((resume[statut.valeur] / totalGeneral) * 100)} % du total`}
              </p>
            </div>
          ))}
        </section>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">

          <section aria-labelledby="titre-parcours" className={`lg:col-span-8 ${CARTE} p-6`}>
            <h2 id="titre-parcours" className="text-base font-bold text-[#142746]">Parcours de vos candidatures</h2>
            <p className="text-xs text-[#657895] mb-5">De l'envoi à l'entretien, sur l'ensemble de vos candidatures.</p>
            <ul className="space-y-4">
              {etapesEntonnoir(resume).map((etape) => (
                <li key={etape.cle}>
                  <div className="flex items-center justify-between text-xs mb-1.5">
                    <span className="font-semibold text-[#142746]">{etape.libelle}</span>
                    <span className="font-bold text-[#6655F5]">
                      {etape.nombre} · {etape.pourcentage} %
                    </span>
                  </div>
                  <div
                    className="w-full bg-[#EAF0FF] h-2 rounded-full overflow-hidden"
                    role="progressbar"
                    aria-label={etape.libelle}
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={etape.pourcentage}
                  >
                    <div className="bg-[#6655F5] h-full rounded-full transition-all" style={{ width: `${etape.pourcentage}%` }}></div>
                  </div>
                </li>
              ))}
            </ul>
          </section>

          <section aria-labelledby="titre-abonnement" className="lg:col-span-4 bg-[#0E1E38] text-white rounded-2xl p-6 shadow-xl space-y-4">
            <div className="flex items-center justify-between gap-3">
              <h2 id="titre-abonnement" className="text-sm font-bold text-white">Mon abonnement</h2>
              {abonnement && (
                <span className="px-3 py-1 rounded-full text-[11px] font-semibold bg-white text-[#0E1E38]">
                  {abonnement.formule}
                </span>
              )}
            </div>
            {abonnement ? (
              <>
                {[
                  { cle: 'offres', libelle: 'Offres consultées', usage: abonnement.offres },
                  { cle: 'lettres', libelle: 'Lettres de motivation', usage: abonnement.lettres },
                ].map(({ cle, libelle, usage }) => (
                  <div key={cle}>
                    <div className="flex items-center justify-between gap-2 text-xs mb-1.5">
                      <span className="font-semibold text-white">{libelle}</span>
                      <span className="text-[#8A9EB8]">{texteUsage(usage)}</span>
                    </div>
                    <div className="w-full bg-[#19365F] h-2 rounded-full overflow-hidden" aria-hidden="true">
                      <div className="bg-white h-full rounded-full" style={{ width: `${pourcentageUsage(usage)}%` }}></div>
                    </div>
                  </div>
                ))}
                <p className="text-xs text-[#8A9EB8]">
                  Renouvellement le {formaterDate(abonnement.renouvellement)}.
                </p>
              </>
            ) : (
              <p className="text-xs text-[#8A9EB8] leading-relaxed">
                {abonnementIndisponible ? 'Informations d\'abonnement indisponibles pour le moment.' : 'Chargement de votre abonnement…'}
              </p>
            )}
          </section>

        </div>

        <section aria-label="Filtres des candidatures" className={`${CARTE} p-6 space-y-5`}>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label htmlFor="recherche-candidatures" className="block text-xs font-semibold text-[#142746] mb-1.5">
                Poste ou entreprise
              </label>
              <div className="relative">
                <Search className="w-4 h-4 text-[#657895] absolute left-3.5 top-1/2 -translate-y-1/2" aria-hidden="true" />
                <input
                  id="recherche-candidatures"
                  type="search"
                  value={rechercheSaisie}
                  onChange={(e) => setRechercheSaisie(e.target.value)}
                  placeholder="Data Analyst"
                  className={`${CHAMP} pl-10`}
                />
              </div>
            </div>
            <div>
              <label htmlFor="ordre-candidatures" className="block text-xs font-semibold text-[#142746] mb-1.5">
                Trier par date d'envoi
              </label>
              <select
                id="ordre-candidatures"
                value={ordre}
                onChange={(e) => {
                  setOrdre(e.target.value);
                  setPage(1);
                }}
                className={CHAMP}
              >
                <option value="recent">Plus récentes d'abord</option>
                <option value="ancien">Plus anciennes d'abord</option>
              </select>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-[#D8E2F0]/60" role="group" aria-label="Filtrer par statut">
            {[{ valeur: '', libelle: 'Toutes' }, ...STATUTS_CANDIDATURE].map((statut) => {
              const actif = filtreStatut === statut.valeur;
              return (
                <button
                  key={statut.valeur || 'toutes'}
                  type="button"
                  aria-pressed={actif}
                  onClick={() => changerFiltre(statut.valeur)}
                  className={`px-4 py-2 rounded-xl text-xs font-semibold transition ${FOCUS} ${
                    actif ? 'bg-[#0E1E38] text-white shadow-sm' : 'bg-[#F6F8FC] text-[#657895] hover:bg-gray-200'
                  }`}
                >
                  {statut.libelle}
                </button>
              );
            })}
          </div>
        </section>

        <section aria-labelledby="titre-liste" className={`${CARTE} overflow-hidden`}>
          <div className="flex items-center justify-between gap-4 px-6 py-4 border-b border-[#D8E2F0]">
            <h2 id="titre-liste" className="text-base font-bold text-[#142746]">Mes candidatures</h2>
            <p className="text-xs text-[#657895] font-medium" aria-live="polite">
              {etat === 'chargement' ? 'Chargement…' : `${donnees.total} candidature${donnees.total > 1 ? 's' : ''}`}
            </p>
          </div>

          {etat === 'erreur' ? (
            <div className="p-12 text-center" role="alert">
              <WifiOff className="w-12 h-12 text-[#657895]/50 mx-auto mb-3" aria-hidden="true" />
              <h3 className="text-base font-bold text-[#142746]">Impossible de charger vos candidatures</h3>
              <p className="text-xs text-[#657895] mt-1 max-w-sm mx-auto">{messageErreur}</p>
              <button type="button" onClick={() => setRechargement((valeur) => valeur + 1)} className={`${BOUTON_SECONDAIRE} mx-auto mt-4`}>
                <RotateCcw className="w-3.5 h-3.5 text-[#657895]" aria-hidden="true" />
                <span>Réessayer</span>
              </button>
            </div>
          ) : premierChargement ? (
            <div className="p-12 flex items-center justify-center gap-3 text-xs text-[#657895]">
              <Loader2 className="w-5 h-5 animate-spin text-[#6655F5]" aria-hidden="true" />
              <span>Chargement de vos candidatures…</span>
            </div>
          ) : donnees.candidatures.length === 0 ? (
            <div className="p-12 text-center">
              <Inbox className="w-12 h-12 text-[#657895]/50 mx-auto mb-3" aria-hidden="true" />
              {filtresActifs ? (
                <>
                  <h3 className="text-base font-bold text-[#142746]">Aucune candidature ne correspond à vos filtres</h3>
                  <p className="text-xs text-[#657895] mt-1 max-w-sm mx-auto">Modifiez la recherche ou choisissez un autre statut.</p>
                </>
              ) : (
                <>
                  <h3 className="text-base font-bold text-[#142746]">Aucune candidature pour l'instant</h3>
                  <p className="text-xs text-[#657895] mt-1 max-w-sm mx-auto">
                    Choisissez une offre recommandée et préparez votre première candidature : elle apparaîtra ici.
                  </p>
                  <button type="button" onClick={() => navigateTo('offers')} className={`${BOUTON_PRINCIPAL} mx-auto mt-4`}>
                    <Briefcase className="w-4 h-4" aria-hidden="true" />
                    <span>Voir les offres recommandées</span>
                  </button>
                </>
              )}
            </div>
          ) : (
            <>
              <div className="hidden lg:block overflow-x-auto">
                <table className="w-full text-left text-xs border-collapse">
                  <caption className="sr-only">Liste de vos candidatures</caption>
                  <thead>
                    <tr className="border-b border-[#D8E2F0] bg-[#F6F8FC]/60 text-[#657895] font-bold uppercase tracking-wider">
                      <th scope="col" className="py-4 px-6">Offre</th>
                      <th scope="col" className="py-4 px-6">Date d'envoi</th>
                      <th scope="col" className="py-4 px-6">Matching</th>
                      <th scope="col" className="py-4 px-6">Statut</th>
                      <th scope="col" className="py-4 px-6">Changer le statut</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#D8E2F0]">
                    {donnees.candidatures.map((candidature) => (
                      <tr key={candidature.id} className="hover:bg-[#F6F8FC]/50 transition">
                        <td className="py-4 px-6">
                          <p className="font-bold text-[#142746]">{candidature.titre}</p>
                          <p className="text-[11px] text-[#657895]">
                            {candidature.entreprise}{candidature.ville ? ` · ${candidature.ville}` : ''}
                          </p>
                        </td>
                        <td className="py-4 px-6 text-[#657895]">{formaterDate(candidature.dateEnvoi)}</td>
                        <td className="py-4 px-6 font-bold text-[#6655F5]">{candidature.score}%</td>
                        <td className="py-4 px-6"><BadgeStatut valeur={candidature.statut} /></td>
                        <td className="py-4 px-6">
                          <SelecteurStatut
                            candidature={candidature}
                            enCours={idEnCours === candidature.id}
                            onChange={changerStatut}
                          />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <ul className="lg:hidden divide-y divide-[#D8E2F0]">
                {donnees.candidatures.map((candidature) => (
                  <li key={candidature.id} className="p-5 space-y-3">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="text-sm font-bold text-[#142746]">{candidature.titre}</p>
                        <p className="text-xs text-[#657895]">
                          {candidature.entreprise}{candidature.ville ? ` · ${candidature.ville}` : ''}
                        </p>
                      </div>
                      <BadgeStatut valeur={candidature.statut} />
                    </div>
                    <div className="flex items-center justify-between text-xs">
                      <span className="text-[#657895]">Envoyée le {formaterDate(candidature.dateEnvoi)}</span>
                      <span className="font-bold text-[#6655F5]">{candidature.score}% de matching</span>
                    </div>
                    <SelecteurStatut
                      candidature={candidature}
                      enCours={idEnCours === candidature.id}
                      onChange={changerStatut}
                    />
                  </li>
                ))}
              </ul>

              <nav aria-label="Pagination des candidatures" className="flex items-center justify-between gap-4 px-6 py-4 border-t border-[#D8E2F0]">
                <button type="button" onClick={() => setPage((valeur) => valeur - 1)} disabled={page <= 1} className={BOUTON_SECONDAIRE}>
                  <ChevronLeft className="w-4 h-4 text-[#657895]" aria-hidden="true" />
                  <span>Précédent</span>
                </button>
                <p className="text-xs text-[#657895] font-medium">
                  Page {page} sur {nombrePages}
                </p>
                <button type="button" onClick={() => setPage((valeur) => valeur + 1)} disabled={page >= nombrePages} className={BOUTON_SECONDAIRE}>
                  <span>Suivant</span>
                  <ChevronRight className="w-4 h-4 text-[#657895]" aria-hidden="true" />
                </button>
              </nav>
            </>
          )}
        </section>

        {donnees.resume.ACCEPTE > 0 && (
          <p className="flex items-start gap-2 text-xs text-[#657895]">
            <AlertTriangle className="w-4 h-4 text-amber-500 shrink-0" aria-hidden="true" />
            <span>Le statut « Réponse » désactive les notifications de votre compte.</span>
          </p>
        )}

      </div>
    </div>
  );
}

function SelecteurStatut({ candidature, enCours, onChange }) {
  return (
    <div className="flex items-center gap-2">
      <select
        value={candidature.statut}
        disabled={enCours}
        onChange={(e) => onChange(candidature, e.target.value)}
        aria-label={`Changer le statut de la candidature ${candidature.titre} chez ${candidature.entreprise}`}
        className={`${CHAMP} lg:w-40 disabled:opacity-60`}
      >
        {STATUTS_CANDIDATURE.map((statut) => (
          <option key={statut.valeur} value={statut.valeur}>{statut.libelle}</option>
        ))}
      </select>
      {enCours && <Loader2 className="w-4 h-4 animate-spin text-[#6655F5] shrink-0" aria-label="Mise à jour en cours" />}
    </div>
  );
}
