# STAGE 3 — PASS A: BLINDED STEELMAN ANALYSIS
Batch ID: batch-2026-12-15-001 | Schema: 0.1.0 | Instructions: v1

## Strict Blind-Protocol Rules
1. Candidate identity has been stripped. DO NOT guess, infer, or name any politician, party, or campaign.
2. Grounding gate: cite ONLY `citation.id` values present in each proposition's `grounded_citations`. NEVER invent DOIs, studies, or URLs.
3. Evidence hierarchy: Tier 1 (meta-analyses, IPCC) > Tier 2 (peer-reviewed journals, INSEE, Eurostat, Cour des comptes, IPP, CAE, RTE) > Tier 3 (working papers, OECD/IMF/OFCE) > Tier 4 (think tanks, never sufficient alone to override Tiers 1-2).
4. Task (Steelman): For each `blind_id`, articulate the strongest, most charitable empirical interpretation of the proposition, identify the strongest supporting grounded citations, and state the conditions under which the claim holds best. Provide balanced bilingual French (`fr`) and English (`en`) output.

## Input Blinded Propositions (JSON)
```json
[
  {
    "blind_id": "a71c22f4-578f-44a1-8ae1-d6e6d0b69e2f",
    "domain": "europe_foreign",
    "claim_type": "fiscal_legal_feasibility",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "La France peut rester membre de l’Union européenne et de la zone euro tout en écartant de manière unilatérale l’application de dispositions des traités européens contraires à une politique économique ou sociale nationale.",
      "en": "France can remain a member of the European Union and the eurozone while unilaterally refusing to apply EU treaty rules that conflict with national economic or social policies."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "31a3632a-0f24-4f91-9986-b2b6c8b786d0",
    "domain": "education",
    "claim_type": "empirical_fact",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "En dix ans, le score moyen des élèves français dans l’enquête PISA de l’OCDE a baissé de 44 points en compréhension de l’écrit et de 38 points en mathématiques, ce qui équivaut à environ deux années de scolarité sur la base d’une correspondance d’environ 20 points par année.",
      "en": "Over ten years, French students' average scores in the OECD PISA survey declined by 44 points in reading and 38 points in mathematics, equivalent to roughly two years of schooling based on a benchmark of 20 points per school year."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "c9c4dbe3-e886-4420-9a87-a0e95f30bf22",
    "domain": "education",
    "claim_type": "causal_policy",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "Recruter 90 000 enseignants supplémentaires dans l’Éducation nationale en France permettrait de réduire sensiblement les effectifs par classe, de garantir le remplacement des enseignants absents et d’améliorer la réussite des élèves en difficulté malgré la crise actuelle d’attractivité des concours.",
      "en": "Recruiting 90,000 additional teachers in France's public school system would substantially reduce class sizes, guarantee coverage of teacher absences, and improve outcomes for struggling students despite current teacher-exam recruitment shortfalls."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "b3c91ca9-32d1-46b5-b112-215701a1096a",
    "domain": "health",
    "claim_type": "causal_policy",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "Déployer plus de 20 000 assistants médicaux, un outil numérique d’orientation des patients par intelligence artificielle et 3 000 docteurs juniors en zones sous-dotées permettrait de dégager 15 à 20 millions de consultations médicales supplémentaires par an en France.",
      "en": "Deploying over 20,000 medical assistants, an AI symptom-triage assistant, and 3,000 junior doctors in underserved areas would free up 15 to 20 million additional medical consultations per year in France."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "72f57945-5759-4c35-b377-4b18987ab3cc",
    "domain": "budget_debt",
    "claim_type": "fiscal_legal_feasibility",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "Réduire les dépenses publiques françaises de 80 milliards d’euros dès l’exercice budgétaire 2028 est faisable sur le plan budgétaire et juridique sans provoquer de contraction récessive majeure de l’activité économique.",
      "en": "Cutting French public spending by 80 billion euros in a single fiscal year (2028) is fiscally and legally feasible without triggering a severe recessionary contraction in economic output."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "e37e41ea-1070-4dd2-8e4e-78aec670a101",
    "domain": "security_justice",
    "claim_type": "empirical_fact",
    "statement_year": 2025,
    "neutral_proposition": {
      "fr": "En France, les mineurs sont aujourd’hui deux fois plus représentés que le reste de la population parmi les mis en cause pour coups et blessures volontaires, et quatre fois plus dans les affaires de trafic de stupéfiants.",
      "en": "In France, minors are currently twice as represented as the rest of the population among suspects in assault and battery cases, and four times as represented in drug-trafficking offenses."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "2f1c6e56-1d9c-4086-9bd2-33f9d36bb538",
    "domain": "budget_debt",
    "claim_type": "fiscal_legal_feasibility",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "Il est budgétairement et macroéconomiquement réalisable de ramener le déficit public français sous 2,5 % du PIB d’ici 2032 sans créer de nouvel impôt, en combinant environ 150 milliards d’euros d’économies sur la dépense publique et les recettes de croissance.",
      "en": "It is fiscally and macroeconomically feasible to bring France's public deficit below 2.5% of GDP by 2032 without creating any new taxes, through roughly 150 billion euros in combined public spending reductions and growth-driven revenues."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "1af234d4-00c4-493c-9f02-2671858a8aa8",
    "domain": "europe_foreign",
    "claim_type": "empirical_fact",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "Depuis 2017, la contribution financière brute de la France au budget de l’Union européenne a augmenté de 40 % et sa contribution nette a presque doublé pour atteindre près de 10 milliards d’euros par an.",
      "en": "Since 2017, France's gross financial contribution to the European Union budget has increased by 40% and its net contribution has nearly doubled to nearly 10 billion euros per year."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "24d35104-d9da-46cb-b9a5-ef2e35d009b2",
    "domain": "economy_tax",
    "claim_type": "causal_policy",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "Réduire de 50 milliards d’euros les impôts de production en France tout en supprimant un montant équivalent d’aides publiques aux entreprises jugées improductives produirait un choc majeur de compétitivité sans creuser le déficit public.",
      "en": "Cutting French production taxes by 50 billion euros while eliminating an equal amount of public business subsidies deemed unproductive would deliver a major competitiveness boost without increasing the public deficit."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "e53bb6b8-cc77-4082-90c0-f2f999512204",
    "domain": "europe_foreign",
    "claim_type": "empirical_fact",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "La France vise actuellement une capacité de production annuelle d’environ 100 000 obus d’artillerie, tandis que l’industrie de défense allemande atteint une capacité de l’ordre de 700 000 obus par an.",
      "en": "France currently targets an annual production capacity of roughly 100,000 artillery shells per year, whereas Germany's defense industry reaches an output scale of approximately 700,000 shells per year."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "83920a64-1c33-423b-a0e1-dbdfb3c8db07",
    "domain": "immigration",
    "claim_type": "causal_policy",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "En matière migratoire, remplacer les centres de rétention administrative (CRA) par des dispositifs d’hébergement ouvert assortis d’un accompagnement juridique constitue une alternative plus efficace sur le plan opérationnel pour le suivi des procédures.",
      "en": "In migration policy, replacing administrative detention centers (CRA) with open-housing arrangements paired with legal case-management support is a more operationally effective alternative for managing immigration procedures."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "fc7542e3-c597-4df0-9d1f-764cc676ee00",
    "domain": "economy_tax",
    "claim_type": "empirical_fact",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "En France, l’inflation cumulée sur cinq ans atteint 20 % tandis que les salaires stagnent en termes réels, et le revenu salarial des femmes demeure inférieur de 22 % à celui des hommes.",
      "en": "In France, cumulative five-year inflation has reached 20% while real wages have stagnated, and women's total wage income remains 22% lower than men's."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "3e8ef323-f5c5-4b7b-86e5-4a21d9866c03",
    "domain": "health",
    "claim_type": "empirical_fact",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "En France, les ménages supportent directement un reste à charge de 9,3 % de la dépense courante de santé, contre 15,5 % en moyenne dans l’Union européenne.",
      "en": "In France, households pay 9.3% of total current healthcare expenditure directly out of pocket, compared with an average of 15.5% in the European Union."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "9927a059-b5ab-4726-9185-fb8efd6112e0",
    "domain": "immigration",
    "claim_type": "fiscal_legal_feasibility",
    "statement_year": 2025,
    "neutral_proposition": {
      "fr": "L’inscription par référendum de l’article 11 d’un « bouclier constitutionnel » en matière migratoire permettrait juridiquement aux juges français d’écarter toute règle contraire de droit de l’Union européenne ou de droit international sans violer les engagements conventionnels de la France ni la Constitution.",
      "en": "Enshrining a 'constitutional shield' on immigration via an Article 11 referendum would legally empower French judges to set aside conflicting European Union and international law without violating France's constitutional revision rules or treaty obligations."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "214369fc-1cf1-4d47-8f9b-1a2589413cd4",
    "domain": "immigration",
    "claim_type": "empirical_fact",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "En France, entre 2024 et 2025, les interpellations d’étrangers en situation irrégulière ont progressé d’environ 30 %, tandis que le taux d’exécution effective des éloignements demeure le principal goulet d’étranglement.",
      "en": "In France between 2024 and 2025, apprehensions of undocumented foreign nationals rose by roughly 30%, while effective enforcement of deportation orders remains the primary bottleneck."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "cb715d42-9ec5-4f5c-bc8c-a8ae5011515d",
    "domain": "budget_debt",
    "claim_type": "fiscal_legal_feasibility",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "La suppression de la quasi-totalité des agences et opérateurs de l’État français permettrait de générer 3,4 milliards d’euros d’économies budgétaires dès l’année 2027.",
      "en": "Abolishing nearly all French state agencies and public operators would generate 3.4 billion euros in budgetary savings in the single year 2027."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "c8a3989f-9162-4596-a762-534188f2b8f4",
    "domain": "energy_climate",
    "claim_type": "causal_policy",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "Investir 200 milliards d’euros d’argent public sur cinq ans en France correspond aux estimations de référence des besoins d’investissement public pour la décarbonation et génère un effet d’entraînement sur l’investissement privé des entreprises et des ménages.",
      "en": "Investing 200 billion euros in public funds over five years in France aligns with benchmark estimates of public decarbonization investment needs and creates a crowding-in effect on private investment by businesses and households."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "5e059196-6935-485f-8bd5-d5ab04f40e65",
    "domain": "budget_debt",
    "claim_type": "fiscal_legal_feasibility",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "Une taxation renforcée ciblant uniquement les 1 % des plus gros héritages en France permettrait de dégager 15 milliards d’euros de recettes fiscales annuelles pour financer une hausse des salaires nets.",
      "en": "Higher inheritance taxation targeting only the top 1% of largest estates in France would generate 15 billion euros in annual tax revenue to finance higher net wages."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "8a9d6dbd-fa98-462d-a3ac-7860c5bdf520",
    "domain": "health",
    "claim_type": "causal_policy",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "Moduler les taux de remboursement de l’Assurance maladie selon la densité médicale territoriale et élargir l’accès direct aux infirmiers, kinésithérapeutes et pharmaciens permet de résorber les déserts médicaux et de désengorger les médecins généralistes sans contraindre leur liberté d’installation.",
      "en": "Differentiating public health-insurance reimbursement rates by local physician density while expanding direct patient access to nurses, physiotherapists, and pharmacists reduces medical deserts and relieves general practitioners without restricting doctors' freedom of location."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "50865637-3428-43c5-a5d3-1aea1844f4bd",
    "domain": "europe_foreign",
    "claim_type": "fiscal_legal_feasibility",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "La saisie définitive par l’Union européenne du capital des avoirs souverains russes gelés afin de financer le soutien militaire et économique à l’Ukraine est juridiquement réalisable en droit international et sans risque majeur pour la stabilité financière de la zone euro.",
      "en": "Permanent confiscation by the European Union of frozen Russian sovereign asset principal to finance military and economic support for Ukraine is legally feasible under international law without major risk to eurozone financial stability."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "7cb476cc-9f8c-4c0d-be4d-a8121464bcc4",
    "domain": "security_justice",
    "claim_type": "empirical_fact",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "En France, depuis 2017, les faits enregistrés de coups et blessures volontaires ont augmenté de 51 %, les homicides de 16 % et les tentatives d’homicide de 90 %.",
      "en": "In France since 2017, recorded assault and battery offenses have risen by 51%, homicides by 16%, and attempted homicides by 90%."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "1d032cd9-1a39-4435-913a-f83ba357edba",
    "domain": "energy_climate",
    "claim_type": "causal_policy",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "Prolonger la durée de fonctionnement des réacteurs nucléaires existants jusqu’à 80 ans réduit le coût du mégawattheure nucléaire, et les nouveaux réacteurs EPR2 produisent de l’électricité à un coût complet inférieur aux énergies renouvelables subventionnées intégrant les coûts d’adaptation du réseau liés à l’intermittence.",
      "en": "Extending the operating lifetime of existing French nuclear reactors to 80 years lowers the unit cost of nuclear electricity, and new EPR2 reactors generate power at a lower full system cost than subsidized renewables once grid-integration costs of intermittency are included."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "b076021c-97cd-44af-8aeb-b5dbdd46e56a",
    "domain": "energy_climate",
    "claim_type": "causal_policy",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "Sortir la France du marché européen de l’électricité afin de fixer les tarifs sur les coûts de production nationaux du parc nucléaire et hydraulique, tout en abaissant la TVA sur l’énergie, permettrait de réduire de 30 % les factures d’électricité et de gaz.",
      "en": "Exiting the European electricity market to set French tariffs according to domestic nuclear and hydroelectric production costs, combined with cutting VAT on energy, would lower electricity and gas bills by 30%."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "d023f0df-01d5-4211-b378-0757e95dec22",
    "domain": "security_justice",
    "claim_type": "fiscal_legal_feasibility",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "En l’état de la jurisprudence constitutionnelle française, l’instauration de peines planchers, la réforme de l’excuse de minorité et le renforcement de la rétention des étrangers jugés dangereux sont juridiquement impossibles sans révision préalable de la Constitution.",
      "en": "Under current French constitutional jurisprudence, enacting mandatory minimum sentences, reforming the juvenile sentencing discount, and expanding detention for foreign nationals deemed dangerous are legally impossible without first amending the Constitution."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "334dcf0f-2fe1-48b6-b977-352c76321044",
    "domain": "immigration",
    "claim_type": "fiscal_legal_feasibility",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "En droit constitutionnel français et en droit de l’Union européenne, le Parlement peut voter tous les deux ans des quotas migratoires limitatifs différenciés par métier, par zone géographique d’origine et par nationalité.",
      "en": "Under French constitutional law and European Union law, the French Parliament can enact binding biennial immigration quotas differentiated by occupation, geographic region of origin, and nationality."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "059a815c-3613-4067-a226-767adfef0ca8",
    "domain": "education",
    "claim_type": "empirical_fact",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "Selon les données de l’OCDE, le système scolaire français figure parmi ceux qui reproduisent le plus fortement les inégalités socio-économiques en Europe, et un enseignant du primaire en France gagne moins qu’un enseignant du primaire au Portugal ou en Slovénie.",
      "en": "According to OECD data, France's school system is among those that reproduce socioeconomic inequality most strongly in Europe, and a primary school teacher in France earns less than a primary school teacher in Portugal or Slovenia."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "9cd13ff0-daa7-46f2-b6c5-22ce5757b1e1",
    "domain": "economy_tax",
    "claim_type": "empirical_fact",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "En France, le coin socio-fiscal représente 47 % du coût total du travail pour un salarié moyen, contre une moyenne européenne de 35 %.",
      "en": "In France, the tax and social-contribution wedge represents 47% of total labor cost for an average worker, compared with a European average of 35%."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "47cef634-0e9f-460a-ac8f-d9295ec6eb70",
    "domain": "economy_tax",
    "claim_type": "causal_policy",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "En France, une baisse de la TVA sur les carburants est inefficace pour faire baisser durablement les prix à la pompe car la réduction fiscale n’est pas garantie d’être intégralement répercutée au consommateur, à l’instar de la baisse de TVA dans la restauration dont l’effet sur les prix aurait été nul.",
      "en": "In France, a VAT reduction on motor fuels is ineffective at lowering retail pump prices because tax cuts are not guaranteed to pass through fully to consumers, as illustrated by the French restaurant VAT cut allegedly having zero effect on consumer prices."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "2df763ee-b3b8-4683-9ea7-d7058124ce32",
    "domain": "health",
    "claim_type": "empirical_fact",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "En vingt-cinq ans, l’hôpital public français a perdu 80 000 lits ainsi que des centaines de maternités et de services d’urgence, tandis que 6 millions de personnes n’ont pas de médecin traitant et que plus d’un tiers de la population vit dans un désert médical.",
      "en": "Over the past twenty-five years, French public hospitals have lost 80,000 beds as well as hundreds of maternity wards and emergency departments, while 6 million residents lack a primary care physician and more than one-third of the population lives in a medical desert."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "974896ab-bb34-468e-be48-8e13ac80d1f9",
    "domain": "education",
    "claim_type": "empirical_fact",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "Les effectifs scolaires en France reculent de plusieurs dizaines de milliers d’élèves par an et devraient diminuer de 1,7 million d’élèves d’ici dix ans sous l’effet de la baisse démographique.",
      "en": "School enrollment in France is declining by tens of thousands of students per year and is projected to fall by 1.7 million students over the next ten years due to demographic decline."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "6e0356bd-0b27-4577-a5e2-e58f0431f784",
    "domain": "energy_climate",
    "claim_type": "causal_policy",
    "statement_year": 2026,
    "neutral_proposition": {
      "fr": "Renégocier les règles européennes de tarification de l’électricité afin que la France fixe de manière autonome son prix intérieur sur la base de son parc nucléaire et hydraulique tout en négociant ses exportations restaurerait durablement la compétitivité énergétique française.",
      "en": "Renegotiating European electricity pricing rules so France sets its domestic tariff autonomously based on its nuclear and hydroelectric fleet while negotiating exports would durably restore French energy competitiveness."
    },
    "grounded_citations": []
  },
  {
    "blind_id": "00218d3e-741f-49ab-886f-49f71edbe198",
    "domain": "security_justice",
    "claim_type": "fiscal_legal_feasibility",
    "statement_year": 2025,
    "neutral_proposition": {
      "fr": "Le recrutement net de 60 000 fonctionnaires supplémentaires dans la police nationale, la gendarmerie et les douanes, accompagné d’une revalorisation salariale, est soutenable sur le plan budgétaire et réalisable au regard des capacités de recrutement et de formation de l’État à l’échelle d’un quinquennat.",
      "en": "A net recruitment of 60,000 additional officers across France's national police, gendarmerie, and customs, paired with pay increases, is fiscally sustainable and operationally feasible within existing state recruitment and training capacity over a five-year term."
    },
    "grounded_citations": []
  }
]
```

## Required Output Format (Strict JSON only)
Return a single JSON object matching:
```json
{
  "batch_id": "batch-2026-12-15-001",
  "stage": "steelman",
  "items": [
    {
      "blind_id": "<uuid>",
      "steelman": {"fr": "...", "en": "..."},
      "supporting_citation_ids": ["<citation_id>"],
      "favorable_assumptions": {"fr": "...", "en": "..."}
    }
  ]
}
```
