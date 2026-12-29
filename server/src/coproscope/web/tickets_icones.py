# -*- coding: utf-8 -*-
from __future__ import annotations

from markupsafe import Markup

TRAITS = {
    "conseil": '<circle cx="5.5" cy="5" r="2.2"/><circle cx="11" cy="5.6" r="1.8"/><path d="M1.6 13c.4-2.6 2-4 3.9-4s3.5 1.4 3.9 4M10 9.4c.3-.2.7-.2 1-.2 1.7 0 3 1.2 3.4 3.6"/>',
    "syndic": '<path d="M2 6.5 8 3l6 3.5M2.5 13.5h11M4 7.5v4.5M6.7 7.5v4.5M9.3 7.5v4.5M12 7.5v4.5"/>',
    "autre": '<path d="M10.4 2.4a3 3 0 0 0-2.7 4.1L2.8 11.4l1.8 1.8 4.9-4.9a3 3 0 0 0 4.1-2.7l-1.8 1.7-1.6-.4-.4-1.6z"/>',
    "personne": '<circle cx="8" cy="8" r="5.5" stroke-dasharray="2.2 1.8"/>',
    "urgence": '<path class="b1" d="M3.5 13.2v-3"/><path class="b2" d="M8 13.2V7.4"/><path class="b3" d="M12.5 13.2V3.8"/>',
    "depasse": '<circle cx="8" cy="8.5" r="5.3"/><path d="M8 5.6v3.2l2 1.3M6 1.8h4"/>',
    "echeance": '<rect x="2.5" y="3.5" width="11" height="10" rx="1.5"/><path d="M2.5 6.6h11M5.5 2v3M10.5 2v3"/>',
    "fin_urgence": '<path d="M4.5 2.5h7M4.5 13.5h7M5.2 2.5c0 3 2.8 3.4 2.8 5.5s-2.8 2.5-2.8 5.5M10.8 2.5c0 3-2.8 3.4-2.8 5.5s2.8 2.5 2.8 5.5"/>',
    "prochaine_action": '<circle cx="8" cy="8" r="5.5"/><path d="M5.6 8h4.8M8.6 6l2 2-2 2"/>',
    "source": '<path d="M2.5 3.5h7M2.5 6.5h7M2.5 9.5h3.5M11.5 7.5v5.6M9.4 11l2.1 2.1 2.1-2.1"/>',
    "panier": '<path d="M2 6h12l-1.3 6.4a1 1 0 0 1-1 .8H4.3a1 1 0 0 1-1-.8zM5.4 6 7 2.6M10.6 6 9 2.6"/>',
    "panier_plein": '<path d="M2 6h12l-1.3 6.4a1 1 0 0 1-1 .8H4.3a1 1 0 0 1-1-.8zM5.4 6 7 2.6M10.6 6 9 2.6"/><path class="plein" d="M4.4 8.2h7.2l-.6 3.4H5z"/>',
    "envoyee": '<path d="M14 2 2 7l4.6 1.8L8.3 13.6l1.9-4.3zM6.6 8.8 14 2"/>',
    "enveloppe": '<rect x="2" y="3.5" width="12" height="9" rx="1.2"/><path d="m2.6 4.6 5.4 4 5.4-4"/>',
    "recue": '<circle cx="8" cy="8" r="5.5"/><path d="m5.5 8.2 1.7 1.7 3.3-3.4"/>',
    "abandonnee": '<circle cx="8" cy="8" r="5.5"/><path d="M5.3 8h5.4"/>',
    "non_notee_clos": '<circle cx="8" cy="8" r="5.5"/><path d="m4.3 11.7 7.4-7.4"/>',
    "outil": '<circle cx="8" cy="8" r="6"/><path d="M6.2 6.3a1.9 1.9 0 1 1 2.6 1.8c-.5.2-.8.6-.8 1.1v.4M8 11.5v.2"/>',
    "liste": '<path d="M5.5 4h8M5.5 8h8M5.5 12h8M2.5 4h.2M2.5 8h.2M2.5 12h.2"/>',
    "chevron": '<path d="m6 3.5 4.5 4.5L6 12.5"/>',
    "loupe": '<circle cx="7" cy="7" r="4.4"/><path d="m10.4 10.4 3.1 3.1"/>',
    "plus": '<path d="M8 3v10M3 8h10"/>',
    "retour": '<path d="M13 8H3.5M7 4.5 3.5 8 7 11.5"/>',
    "copier": '<rect x="5.5" y="5.5" width="8" height="8" rx="1.2"/><path d="M10.5 5.5V3.7a1.2 1.2 0 0 0-1.2-1.2H3.7a1.2 1.2 0 0 0-1.2 1.2v5.6a1.2 1.2 0 0 0 1.2 1.2h1.8"/>',
    "lien": '<path d="M6.6 9.4 9.4 6.6M7 4.6l1-1a2.5 2.5 0 0 1 3.5 3.5l-1 1M9 11.4l-1 1A2.5 2.5 0 0 1 4.5 9l1-1"/>',
    "touchee": '<circle cx="8" cy="5" r="2.5"/><path d="M3 13.5c.5-2.8 2.5-4.3 5-4.3s4.5 1.5 5 4.3"/>',
    "charge": '<rect x="3" y="2.5" width="10" height="11" rx="1.5"/><circle cx="8" cy="6.6" r="1.8"/><path d="M5.5 11.6c.4-1.4 1.3-2 2.5-2s2.1.6 2.5 2"/>',
    "piece": '<path d="M4 2.5h5l3 3v8H4zM9 2.5v3h3"/>',
    "etape": '<path d="M2.5 12.5h3.2v-3h3.2v-3h3.2v-3"/>',
    "cite": '<path d="M3 9.5c0-3 1-4.5 3-5M3 9.5h3v3H3zM9.5 9.5c0-3 1-4.5 3-5M9.5 9.5h3v3h-3z"/>',
    "reprise": '<rect x="2" y="3" width="12" height="3" rx=".8"/><path d="M3 6v7h10V6M6.5 8.5h3"/>',
    "ticket": '<path d="M2 4.5h12v2a1.5 1.5 0 0 0 0 3v2H2v-2a1.5 1.5 0 0 0 0-3z"/>',
    "fermer": '<path d="m4 4 8 8M12 4l-8 8"/>',
    "menu": '<path d="M2.5 4h11M2.5 8h11M2.5 12h11"/>',
    "decision": '<path d="M3 13.5h7M4.5 11.5l5-5M7.5 3.5l5 5M6 5l3-3 5 5-3 3z"/>',
    "document": '<path d="M4 2.5h5l3 3v8H4zM9 2.5v3h3M6 8.5h4M6 10.8h4"/>',
    "lot": '<path d="M2.5 13.5V6L8 2.5 13.5 6v7.5zM6.5 13.5v-4h3v4"/>',
    "interlocuteur": '<rect x="2.5" y="4.5" width="11" height="8.5" rx="1.2"/><path d="M6 4.5v-2h4v2M2.5 8h11"/>',
    "cercle": '<circle cx="8" cy="8" r="5.5"/>',
    "crayon": '<path d="M10.8 2.7a1.6 1.6 0 0 1 2.3 2.3L5.6 12.5 2.5 13.5l1-3.1zM9.6 3.9l2.5 2.5"/>',
    "note": '<path d="M3 2.5h10v8l-3 3H3zM10 13.5v-3h3M5.5 6h5M5.5 8.5h3"/>',
    "options": '<circle cx="3.5" cy="8" r="1"/><circle cx="8" cy="8" r="1"/><circle cx="12.5" cy="8" r="1"/>',
    "trombone": '<path d="m11.6 7.4-4.5 4.5a2.3 2.3 0 0 1-3.3-3.3l5.2-5.2a1.5 1.5 0 0 1 2.2 2.2L6.1 10.7a.8.8 0 0 1-1.1-1.1l4.2-4.2"/>',
    "cloche": '<path d="M4 11.2V7.4a4 4 0 0 1 8 0v3.8l1.3 1.4H2.7zM6.5 14a1.6 1.6 0 0 0 3 0"/>',
}


def ico(nom: str, classe: str = "") -> Markup:
    return Markup('<svg class="ico %s" viewBox="0 0 16 16" aria-hidden="true" focusable="false">%s</svg>'
                  % (classe, TRAITS[nom]))
