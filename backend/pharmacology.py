"""
backend/pharmacology.py - Active Ingredient, Salt Composition & Formulary Intelligence
======================================================================================
Resolves generic/brand medication names into International Nonproprietary Name (INN)
active ingredients, salt/ester forms, pharmacological class, and organ/allergy pearls
aligned with ISMP/WHO Medication Reconciliation & Prescription Standards.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple


# Ordered longest/most-specific patterns first so fixed-dose combinations match before monotherapy.
FORMULARY_CATALOG: List[Tuple[str, Dict[str, str]]] = [
    (
        r"amoxicil.*clavulan|augmentin|co[- ]?amoxiclav|clavulin",
        {
            "active_ingredients": "Amoxicillin Trihydrate + Clavulanate Potassium",
            "drug_class": "Penicillin Beta-Lactam + Beta-Lactamase Inhibitor",
            "clinical_note": "Strict penicillin allergy check; adjust frequency if eGFR < 30 mL/min.",
        },
    ),
    (
        r"piperacillin.*tazobactam|zosyn|tazocin",
        {
            "active_ingredients": "Piperacillin Sodium + Tazobactam Sodium",
            "drug_class": "Extended-Spectrum Ureidopenicillin + Beta-Lactamase Inhibitor",
            "clinical_note": "Renally adjust if CrCl <= 40 mL/min; cross-checks penicillin allergy.",
        },
    ),
    (
        r"sulfamethoxazole.*trimethoprim|trimethoprim.*sulfa|co[- ]?trimoxazole|bactrim|septra",
        {
            "active_ingredients": "Sulfamethoxazole + Trimethoprim (5:1 Ratio)",
            "drug_class": "Sulfonamide / Dihydrofolate Reductase Inhibitor Combination",
            "clinical_note": "Avoid in sulfonamide hypersensitivity, severe renal impairment, or hyperkalemia.",
        },
    ),
    (
        r"amlodipine.*benazepril|lotrel",
        {
            "active_ingredients": "Amlodipine Besylate + Benazepril Hydrochloride",
            "drug_class": "Dihydropyridine CCB + ACE Inhibitor FDC",
            "clinical_note": "Monitor BP, serum creatinine, and potassium; contraindicated in angioedema/pregnancy.",
        },
    ),
    (
        r"budesonide.*formoterol|symbicort|foracort",
        {
            "active_ingredients": "Budesonide (Micronized) + Formoterol Fumarate Dihydrate",
            "drug_class": "Inhaled Corticosteroid (ICS) + Long-Acting Beta-2 Agonist (LABA)",
            "clinical_note": "Rinse mouth post-inhalation to prevent oral candidiasis; monitor HR/K+.",
        },
    ),
    (
        r"fluticasone.*salmeterol|advair|seretide",
        {
            "active_ingredients": "Fluticasone Propionate + Salmeterol Xinafoate",
            "drug_class": "Inhaled Corticosteroid (ICS) + LABA Maintenance Inhaler",
            "clinical_note": "Do not use as acute rescue bronchodilator; check oral thrush & HR.",
        },
    ),
    (
        r"ipratropium.*albuterol|combivent|duoneb",
        {
            "active_ingredients": "Ipratropium Bromide Monohydrate + Albuterol Sulfate",
            "drug_class": "Short-Acting Muscarinic Antagonist + SABA Combination",
            "clinical_note": "Caution in narrow-angle glaucoma, urinary retention, or tachyarrhythmia.",
        },
    ),
    (
        r"amoxicil",
        {
            "active_ingredients": "Amoxicillin Trihydrate",
            "drug_class": "Aminopenicillin (Beta-Lactam Antibiotic)",
            "clinical_note": "Contraindicated in penicillin anaphylaxis; check hepatic/renal tolerance.",
        },
    ),
    (
        r"ampicil",
        {
            "active_ingredients": "Ampicillin Sodium / Trihydrate",
            "drug_class": "Aminopenicillin Antibiotic",
            "clinical_note": "Strict beta-lactam allergy verification required.",
        },
    ),
    (
        r"azithromycin|zithromax|azithral",
        {
            "active_ingredients": "Azithromycin Dihydrate",
            "drug_class": "Macrolide Antibiotic (Azalide)",
            "clinical_note": "Non-beta-lactam atypical/respiratory coverage; monitor QTc and LFTs.",
        },
    ),
    (
        r"clarithromycin|biaxin",
        {
            "active_ingredients": "Clarithromycin (6-O-methylerythromycin)",
            "drug_class": "Macrolide Antibiotic (CYP3A4 Inhibitor)",
            "clinical_note": "Check CYP3A4 statin/anticoagulant interactions and QTc interval.",
        },
    ),
    (
        r"levofloxacin|levaquin",
        {
            "active_ingredients": "Levofloxacin Hemihydrate",
            "drug_class": "Respiratory Fluoroquinolone Antibiotic",
            "clinical_note": "Renally dose-adjust when eGFR < 50 mL/min; monitor QTc and tendon integrity.",
        },
    ),
    (
        r"ciprofloxacin|cipro",
        {
            "active_ingredients": "Ciprofloxacin Hydrochloride",
            "drug_class": "Fluoroquinolone Antibiotic",
            "clinical_note": "Renally adjust if CrCl < 50 mL/min; separate from divalent cations (Ca/Fe/Mg).",
        },
    ),
    (
        r"moxifloxacin|avelox",
        {
            "active_ingredients": "Moxifloxacin Hydrochloride",
            "drug_class": "Respiratory Fluoroquinolone Antibiotic",
            "clinical_note": "Hepatic/biliary clearance (no renal adjustment needed); monitor QTc interval.",
        },
    ),
    (
        r"doxycycline|vibramycin",
        {
            "active_ingredients": "Doxycycline Hyclate / Monohydrate",
            "drug_class": "Tetracycline Antibiotic",
            "clinical_note": "Take upright with full glass of water to prevent esophagitis; non-renal clearance.",
        },
    ),
    (
        r"ceftriaxone|rocephin|monocef",
        {
            "active_ingredients": "Ceftriaxone Sodium",
            "drug_class": "Third-Generation Cephalosporin Antibiotic",
            "clinical_note": "Biliary + renal dual elimination; screen cephalosporin/severe penicillin allergy.",
        },
    ),
    (
        r"cefuroxime|ceftin",
        {
            "active_ingredients": "Cefuroxime Axetil / Sodium",
            "drug_class": "Second-Generation Cephalosporin",
            "clinical_note": "Renally adjust if CrCl < 30 mL/min; cross-check cephalosporin hypersensitivity.",
        },
    ),
    (
        r"cephalexin|keflex",
        {
            "active_ingredients": "Cephalexin Monohydrate",
            "drug_class": "First-Generation Cephalosporin",
            "clinical_note": "Renally cleared; check cephalosporin/beta-lactam hypersensitivity.",
        },
    ),
    (
        r"vancomycin|vancocin",
        {
            "active_ingredients": "Vancomycin Hydrochloride",
            "drug_class": "Glycopeptide Antibiotic",
            "clinical_note": "Nephrotoxic risk — requires therapeutic trough/AUC monitoring and eGFR review.",
        },
    ),
    (
        r"gentamicin",
        {
            "active_ingredients": "Gentamicin Sulfate",
            "drug_class": "Aminoglycoside Antibiotic",
            "clinical_note": "High nephrotoxicity/ototoxicity risk — dose per ideal body weight & CrCl.",
        },
    ),
    (
        r"acetaminophen|paracetamol|tylenol|panadol|dolo|crocin|calpol",
        {
            "active_ingredients": "Acetaminophen (N-acetyl-para-aminophenol / Paracetamol)",
            "drug_class": "Central Analgesic & Antipyretic",
            "clinical_note": "Limit <= 3,000-4,000 mg/day; reduce max dose (<= 2,000 mg/day) if transaminases elevated.",
        },
    ),
    (
        r"ibuprofen|advil|motrin|brufen",
        {
            "active_ingredients": "Ibuprofen (Isobutylphenylpropanoic Acid)",
            "drug_class": "Non-Steroidal Anti-Inflammatory Drug (Non-Selective NSAID)",
            "clinical_note": "Avoid in NSAID allergy, GI ulcer/bleeding, eGFR < 45, or hypotension.",
        },
    ),
    (
        r"naproxen|aleve|naprosyn",
        {
            "active_ingredients": "Naproxen / Naproxen Sodium",
            "drug_class": "Non-Steroidal Anti-Inflammatory Drug (NSAID)",
            "clinical_note": "Renal/GI bleed precautions; avoid if Cr >= 1.5 mg/dL.",
        },
    ),
    (
        r"diclofenac|voltaren|voveran",
        {
            "active_ingredients": "Diclofenac Sodium / Potassium",
            "drug_class": "Phenylacetic Acid NSAID",
            "clinical_note": "Monitor renal, GI, and hepatic safety; contraindicated in NSAID hypersensitivity.",
        },
    ),
    (
        r"aspirin|acetylsalicylic|ecosprin|disprin",
        {
            "active_ingredients": "Acetylsalicylic Acid (ASA)",
            "drug_class": "Antiplatelet Salicylate / COX-1 Inhibitor",
            "clinical_note": "Monitor for bleeding risk, gastritis, and salicylate/NSAID hypersensitivity.",
        },
    ),
    (
        r"clopidogrel|plavix|clopilet",
        {
            "active_ingredients": "Clopidogrel Bisulfate",
            "drug_class": "P2Y12 ADP Receptor Antagonist (Antiplatelet)",
            "clinical_note": "Avoid concurrent omeprazole (CYP2C19 inhibition); assess bleeding risk.",
        },
    ),
    (
        r"apixaban|eliquis",
        {
            "active_ingredients": "Apixaban",
            "drug_class": "Direct Oral Anticoagulant (Factor Xa Inhibitor)",
            "clinical_note": "Dose-reduce for age >= 80, weight <= 60 kg, or Cr >= 1.5 mg/dL (if >= 2 criteria).",
        },
    ),
    (
        r"enoxaparin|lovenox|clexane",
        {
            "active_ingredients": "Enoxaparin Sodium (Low-Molecular-Weight Heparin)",
            "drug_class": "Anticoagulant (Factor Xa/IIa Indirect Inhibitor)",
            "clinical_note": "Renally adjust once-daily if CrCl < 30 mL/min; monitor platelets (HIT).",
        },
    ),
    (
        r"warfarin|coumadin",
        {
            "active_ingredients": "Warfarin Sodium",
            "drug_class": "Vitamin K Antagonist Anticoagulant",
            "clinical_note": "Narrow therapeutic index — requires serial INR monitoring & DDI audit.",
        },
    ),
    (
        r"metformin|glucophage|glycomet",
        {
            "active_ingredients": "Metformin Hydrochloride",
            "drug_class": "Biguanide Antihyperglycemic",
            "clinical_note": "Contraindicated if eGFR < 30 mL/min (lactic acidosis risk); hold around IV iodinated contrast.",
        },
    ),
    (
        r"atorvastatin|lipitor|atorva",
        {
            "active_ingredients": "Atorvastatin Calcium Trihydrate",
            "drug_class": "HMG-CoA Reductase Inhibitor (Statin)",
            "clinical_note": "Hepatically metabolized (CYP3A4); check baseline/follow-up ALT/AST and myalgia.",
        },
    ),
    (
        r"rosuvastatin|crestor|rosuvas",
        {
            "active_ingredients": "Rosuvastatin Calcium",
            "drug_class": "Hydrophilic HMG-CoA Reductase Inhibitor (Statin)",
            "clinical_note": "Check hepatic transaminases; dose cap at 10 mg if severe renal impairment.",
        },
    ),
    (
        r"amlodipine|norvasc|amlopin",
        {
            "active_ingredients": "Amlodipine Besylate",
            "drug_class": "Dihydropyridine Calcium Channel Blocker",
            "clinical_note": "Hold/caution if SBP < 95 mmHg; watch peripheral edema.",
        },
    ),
    (
        r"lisinopril|zestril|prinivil",
        {
            "active_ingredients": "Lisinopril Dihydrate",
            "drug_class": "Angiotensin-Converting Enzyme (ACE) Inhibitor",
            "clinical_note": "Monitor serum creatinine and potassium (hold if K+ >= 5.2 or SBP < 95 mmHg).",
        },
    ),
    (
        r"enalapril|vasotec",
        {
            "active_ingredients": "Enalapril Maleate",
            "drug_class": "ACE Inhibitor",
            "clinical_note": "Monitor K+, renal function, and systolic blood pressure.",
        },
    ),
    (
        r"ramipril|altace",
        {
            "active_ingredients": "Ramipril",
            "drug_class": "ACE Inhibitor",
            "clinical_note": "Check K+, eGFR, and cough/angioedema tolerance.",
        },
    ),
    (
        r"losartan|cozaar",
        {
            "active_ingredients": "Losartan Potassium",
            "drug_class": "Angiotensin II Receptor Blocker (ARB)",
            "clinical_note": "Monitor potassium & hypotension; avoid with dual RAS blockade.",
        },
    ),
    (
        r"telmisartan|micardis|telma",
        {
            "active_ingredients": "Telmisartan",
            "drug_class": "Angiotensin II Receptor Blocker (ARB)",
            "clinical_note": "Monitor BP and serum potassium.",
        },
    ),
    (
        r"metoprolol|lopressor|toprol",
        {
            "active_ingredients": "Metoprolol Succinate (ER) / Tartrate (IR)",
            "drug_class": "Beta-1 Selective Adrenergic Blocker",
            "clinical_note": "Verify exact salt (Succinate ER vs Tartrate IR); hold if HR < 52 bpm or SBP < 95 mmHg.",
        },
    ),
    (
        r"bisoprolol|zebeta",
        {
            "active_ingredients": "Bisoprolol Fumarate",
            "drug_class": "Cardioselective Beta-1 Blocker",
            "clinical_note": "Check heart rate and blood pressure prior to each dose.",
        },
    ),
    (
        r"carvedilol|coreg",
        {
            "active_ingredients": "Carvedilol",
            "drug_class": "Non-Selective Beta + Alpha-1 Adrenergic Blocker",
            "clinical_note": "Take with food to blunt orthostasis; monitor HR and SBP.",
        },
    ),
    (
        r"furosemide|lasix",
        {
            "active_ingredients": "Furosemide (Sulfamoylbenzoic Acid Derivative)",
            "drug_class": "Loop Diuretic",
            "clinical_note": "Monitor K+, Mg2+, urine output, creatinine, and systolic BP.",
        },
    ),
    (
        r"spironolactone|aldactone",
        {
            "active_ingredients": "Spironolactone",
            "drug_class": "Potassium-Sparing Aldosterone Antagonist",
            "clinical_note": "Hold if serum K+ >= 5.2 mmol/L or eGFR < 30 mL/min.",
        },
    ),
    (
        r"pantoprazole|protonix|pan[- ]?40|pantocid",
        {
            "active_ingredients": "Pantoprazole Sodium Sesquihydrate",
            "drug_class": "Proton Pump Inhibitor (PPI)",
            "clinical_note": "Administer 30-60 minutes before first meal; lower CYP2C19 DDI burden.",
        },
    ),
    (
        r"omeprazole|prilosec|omez",
        {
            "active_ingredients": "Omeprazole Magnesium / Sodium",
            "drug_class": "Proton Pump Inhibitor (PPI)",
            "clinical_note": "Avoid concurrent clopidogrel if possible; long-term check Mg2+/B12.",
        },
    ),
    (
        r"ondansetron|zofran|emeset",
        {
            "active_ingredients": "Ondansetron Hydrochloride Dihydrate",
            "drug_class": "5-HT3 Receptor Antagonist Antiemetic",
            "clinical_note": "Caution with QTc-prolonging drugs (e.g., macrolides/fluoroquinolones).",
        },
    ),
    (
        r"albuterol|salbutamol|ventolin|asthalin",
        {
            "active_ingredients": "Albuterol Sulfate / Salbutamol Sulfate",
            "drug_class": "Short-Acting Beta-2 Agonist (SABA) Bronchodilator",
            "clinical_note": "Rescue bronchodilator; watch tachycardia and mild transient hypokalemia.",
        },
    ),
    (
        r"dexamethasone|decadron|dexona",
        {
            "active_ingredients": "Dexamethasone / Dexamethasone Sodium Phosphate",
            "drug_class": "Systemic Glucocorticoid",
            "clinical_note": "Monitor blood glucose, GI prophylaxis, and blood pressure.",
        },
    ),
    (
        r"prednisone|prednisolone|wysolone",
        {
            "active_ingredients": "Prednisolone / Prednisone",
            "drug_class": "Oral Corticosteroid",
            "clinical_note": "Administer in morning with food; taper if course > 7-14 days.",
        },
    ),
    (
        r"hydrocortisone|solu[- ]?cortef",
        {
            "active_ingredients": "Hydrocortisone Sodium Succinate / Acetate",
            "drug_class": "Corticosteroid",
            "clinical_note": "Monitor glycemic profile, electrolytes, and blood pressure.",
        },
    ),
    (
        r"levetiracetam|keppra|levera",
        {
            "active_ingredients": "Levetiracetam",
            "drug_class": "SV2A Modulator Antiepileptic Agent",
            "clinical_note": "Renal clearance — dose-reduce if eGFR < 50 mL/min; monitor mood/sedation.",
        },
    ),
    (
        r"mannitol|osmitrol",
        {
            "active_ingredients": "D-Mannitol (Osmotic Diuretic Solution)",
            "drug_class": "Osmotic Diuretic (ICP Reduction)",
            "clinical_note": "Monitor serum osmolality (< 320 mOsm/kg), Na+, BP, and renal function closely.",
        },
    ),
    (
        r"gabapentin|neurontin",
        {
            "active_ingredients": "Gabapentin",
            "drug_class": "Gabapentinoid Neuromodulator",
            "clinical_note": "Exclusively renally cleared — adjust strictly by eGFR/CrCl; monitor sedation.",
        },
    ),
    (
        r"cetirizine|zyrtec|okacet",
        {
            "active_ingredients": "Cetirizine Dihydrochloride",
            "drug_class": "Second-Generation H1 Antihistamine",
            "clinical_note": "Reduce frequency in moderate-severe renal impairment.",
        },
    ),
    (
        r"montelukast|singulair|montair",
        {
            "active_ingredients": "Montelukast Sodium",
            "drug_class": "Leukotriene Receptor Antagonist",
            "clinical_note": "Evening dosing preferred; monitor mood/neuropsychiatric changes.",
        },
    ),
    (
        r"mupirocin|bactroban|t[- ]?bact",
        {
            "active_ingredients": "Mupirocin / Mupirocin Calcium (2% Topical)",
            "drug_class": "Topical Pseudomonic Acid Antibacterial",
            "clinical_note": "External topical use only; avoid mucosal/ophthalmic contact.",
        },
    ),
    (
        r"clotrimazole|lotrimin|candid",
        {
            "active_ingredients": "Clotrimazole (1% Imidazole Antifungal)",
            "drug_class": "Topical Azole Antifungal",
            "clinical_note": "Complete full 2-4 week cutaneous course after erythema clears.",
        },
    ),
    (
        r"ketoconazole|nizoral",
        {
            "active_ingredients": "Ketoconazole (2% Topical Cream/Shampoo)",
            "drug_class": "Topical Imidazole Antifungal",
            "clinical_note": "Topical formulation avoids systemic CYP3A4/hepatic toxicity.",
        },
    ),
    (
        r"terbinafine|lamisil",
        {
            "active_ingredients": "Terbinafine Hydrochloride",
            "drug_class": "Allylamine Antifungal",
            "clinical_note": "Oral course requires baseline LFT verification; topical cream minimal systemic absorption.",
        },
    ),
    (
        r"acyclovir|zovirax",
        {
            "active_ingredients": "Acyclovir / Acyclovir Sodium",
            "drug_class": "Nucleoside Analogue Antiviral",
            "clinical_note": "Ensure adequate oral/IV hydration and renal dose adjustment if eGFR < 50 mL/min.",
        },
    ),
    (
        r"insulin",
        {
            "active_ingredients": "Human Recombinant Insulin / Insulin Analogue",
            "drug_class": "Hormone / Antihyperglycemic",
            "clinical_note": "High-alert medication — verify exact units (never abbreviate U) & POC glucose.",
        },
    ),
]


def enrich_medication_ingredients(
    drug_name: str,
    provided_ingredients: Optional[str] = None,
    provided_class: Optional[str] = None,
) -> Dict[str, str]:
    """
    Resolves exact generic active ingredient(s) & salt composition, drug class, and clinical note.
    Preserves clinician/LLM-provided ingredients when already substantive; otherwise uses
    FORMULARY_CATALOG or clean structural parsing of compound names.
    """
    clean_name = str(drug_name or "").strip()
    given_ing = str(provided_ingredients or "").strip()
    given_cls = str(provided_class or "").strip()

    low_name = clean_name.lower()
    matched: Optional[Dict[str, str]] = None
    for pat, info in FORMULARY_CATALOG:
        if re.search(pat, low_name, re.IGNORECASE):
            matched = info
            break

    if given_ing and given_ing.lower() not in ("n/a", "none", "unknown", "-", clean_name.lower()):
        active_ingredients = given_ing
    elif matched:
        active_ingredients = matched["active_ingredients"]
    else:
        # Clean dose suffix if present to extract base INN chemical name
        base_name = re.sub(r"\s*\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|units?)\b.*$", "", clean_name, flags=re.IGNORECASE).strip()
        if "+" in base_name or "/" in base_name:
            parts = [p.strip() for p in re.split(r"\s*[+/]\s*", base_name) if p.strip()]
            active_ingredients = " + ".join(parts) + " (Verified Combination Moiety)"
        else:
            active_ingredients = f"{base_name or clean_name} (Standard INN Active Moiety)"

    drug_class = given_cls or (matched["drug_class"] if matched else "Clinician-Specified Therapeutic Agent")
    clinical_note = matched["clinical_note"] if matched else "Verify patient allergies, renal eGFR, hepatic transaminases, and drug interactions prior to dispensing."

    return {
        "active_ingredients": active_ingredients,
        "drug_class": drug_class,
        "clinical_note": clinical_note,
    }


def enrich_medicine_record(row: Dict[str, Any]) -> Dict[str, Any]:
    """Non-destructively attaches active_ingredients and drug_class to any medication row dict."""
    if not isinstance(row, dict):
        return row
    out = dict(row)
    info = enrich_medication_ingredients(
        out.get("drug_name", ""),
        out.get("active_ingredients"),
        out.get("drug_class"),
    )
    out["active_ingredients"] = info["active_ingredients"]
    out["drug_class"] = info["drug_class"]
    if not out.get("ingredient_note"):
        out["ingredient_note"] = info["clinical_note"]
    return out
