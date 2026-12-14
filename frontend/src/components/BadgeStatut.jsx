import React from 'react';
import { statutDepuisValeur } from '../services/statutsCandidature.js';

export default function BadgeStatut({ valeur }) {
  const statut = statutDepuisValeur(valeur);
  return (
    <span className={`px-3 py-1 rounded-full text-[11px] font-semibold inline-block whitespace-nowrap ${statut.badge}`}>
      {statut.libelle}
    </span>
  );
}
