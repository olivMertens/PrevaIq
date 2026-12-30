"""
Persona definitions and configurations for WorkbenchIQ.

This module defines different industry personas (Underwriting, Claims, Mortgage)
with their specific field schemas, prompts, and analyzer configurations.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Any


class PersonaType(str, Enum):
    """Available persona types in WorkbenchIQ."""
    UNDERWRITING = "underwriting"
    LIFE_HEALTH_CLAIMS = "life_health_claims"
    AUTOMOTIVE_CLAIMS = "automotive_claims"
    HABITATION_CLAIMS = "habitation_claims"
    MORTGAGE_UNDERWRITING = "mortgage_underwriting"
    MORTGAGE = "mortgage"
    # Legacy aliases for backward compatibility
    CLAIMS = "claims"  # Maps to life_health_claims
    PROPERTY_CASUALTY_CLAIMS = "property_casualty_claims"  # Legacy alias


@dataclass
class PersonaConfig:
    """Configuration for a specific persona."""
    id: str
    name: str
    description: str
    icon: str  # Emoji or icon identifier
    color: str  # Primary color for UI theming
    field_schema: Dict[str, Any]
    default_prompts: Dict[str, Dict[str, str]]
    custom_analyzer_id: str
    enabled: bool = True  # Whether this persona is fully implemented
    # Multimodal analyzer support (for automotive claims)
    image_analyzer_id: Optional[str] = None
    video_analyzer_id: Optional[str] = None


# =============================================================================
# UNDERWRITING PERSONA CONFIGURATION
# =============================================================================

UNDERWRITING_FIELD_SCHEMA = {
    "name": "UnderwritingFields",
    "fields": {
        # ===== Personal Information =====
        "ApplicantName": {
            "type": "string",
            "description": "Full legal name of the insurance applicant, typically found at the top of the application form in Section 1 or Personal Details section. May be labeled as 'Name', 'Applicant Name', 'Proposed Insured', 'Insured Name', or 'Full Name'. Format is usually FirstName MiddleName LastName or LastName, FirstName.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "DateOfBirth": {
            "type": "date",
            "description": "Applicant's date of birth, typically found near the top of the application in the personal information section. May be labeled as 'Date of Birth', 'DOB', 'Birth Date', or 'D.O.B.'. Accepts formats like MM/DD/YYYY, DD-MM-YYYY, or Month DD, YYYY.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "Age": {
            "type": "number",
            "description": "Current age of the applicant in years, typically found in the personal details section. May be labeled as 'Age', 'Current Age', 'Age at Application', or 'Age Last Birthday'. Should be a whole number.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "Gender": {
            "type": "string",
            "description": "Biological sex or gender of the applicant, typically found in personal information section near name and date of birth. May be labeled as 'Sex', 'Gender', 'M/F', or shown as checkboxes. Common values: Male, Female, M, F, or Other.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "Nationality": {
            "type": "string",
            "description": "Nationality or citizenship of the applicant, often found in personal or residency information section. May be labeled as 'Nationality', 'Citizenship', 'Country of Citizenship', or 'Citizen of'. Extract the country name.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "Residency": {
            "type": "string",
            "description": "Current country, province/state, or city of residence, typically found in contact information or address section. May be labeled as 'Residence', 'Country of Residence', 'Residential Address', 'Province/State', or 'Place of Residence'. Include city and country/state if available.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "Occupation": {
            "type": "string",
            "description": "Current occupation, job title, or profession of the applicant, typically found in occupation/employment section. May be labeled as 'Occupation', 'Profession', 'Employment', 'Job Title', 'Current Position', or 'Nature of Work'. Extract the specific job title or description.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "Height": {
            "type": "string",
            "description": "Height of the applicant, typically found in physical examination or medical information section. May be labeled as 'Height', 'Ht.', or 'Stature'. Include units such as feet/inches (e.g., 5'10\"), centimeters (e.g., 178 cm), or meters.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "Weight": {
            "type": "string",
            "description": "Body weight of the applicant, typically found in physical examination section near height. May be labeled as 'Weight', 'Wt.', 'Body Weight', or 'Current Weight'. Include units such as pounds (lb), kilograms (kg), or lbs.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Policy Information =====
        "PolicyProduct": {
            "type": "string",
            "description": "Name or type of the insurance product being applied for, typically found at the top of the application or in product selection section. May be labeled as 'Policy Type', 'Product Name', 'Plan Name', 'Insurance Product', 'Coverage Type', or 'Policy Applied For'. Examples: Term Life, Whole Life, Universal Life, Critical Illness.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "CoverageAmount": {
            "type": "string",
            "description": "Total sum insured or face amount of coverage requested, typically found in policy details section near product name. May be labeled as 'Coverage Amount', 'Sum Insured', 'Face Amount', 'Death Benefit', 'Amount of Insurance', or 'Coverage'. Include currency symbol (e.g., $500,000, CAD 1,000,000).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "PremiumAmount": {
            "type": "string",
            "description": "Premium amount to be paid, typically found in policy details or premium calculation section. May be labeled as 'Premium', 'Monthly Premium', 'Annual Premium', 'Premium Amount', or 'Payment Amount'. Include currency and payment frequency (e.g., $150/month, $1,800 annually).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "RatingClass": {
            "type": "string",
            "description": "Underwriting risk classification or rating class assigned, typically found in underwriting decision or rating section. May be labeled as 'Rating', 'Risk Class', 'Rating Class', 'Classification', 'Underwriting Class', or 'Health Rating'. Common values: Preferred Plus, Preferred, Standard Plus, Standard, Substandard, Table Rating (A-J).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Family History =====
        "FamilyHistory": {
            "type": "array",
            "description": "Family medical history information, typically found in family history section or medical questionnaire. May be labeled as 'Family History', 'Family Medical History', 'History of Parents/Siblings', or 'Hereditary Conditions'.",
            "items": {
                "type": "object",
                "properties": {
                    "relationship": {
                        "type": "string",
                        "description": "Relationship to applicant (Father, Mother, Brother, Sister, Paternal Grandfather, etc.)"
                    },
                    "condition": {
                        "type": "string",
                        "description": "Medical condition or cause of death (Heart Disease, Cancer, Diabetes, Stroke, etc.)"
                    },
                    "ageAtDiagnosis": {
                        "type": "string",
                        "description": "Age when condition was diagnosed or age at death"
                    },
                    "livingStatus": {
                        "type": "string",
                        "description": "Living or Deceased"
                    }
                }
            },
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "FamilyHistorySummary": {
            "type": "string",
            "description": "Summary of family medical history in text format, found in section 2 (Family history) or family history questionnaire. Include for each family member: relationship (Father, Mother, Brother, Sister), current age or age at death, state of health or cause of death, and any hereditary conditions (heart disease, cancer, diabetes, kidney disease, mental illness, neurological conditions). Format as semicolon-separated entries like 'Father: Age at death 65, Cause: heart disease; Mother: Age 70, Living, Healthy'.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Blood Pressure =====
        "BloodPressureReadings": {
            "type": "array",
            "description": "Blood pressure measurements, typically found in examination results or vital signs section. May be labeled as 'Blood Pressure', 'BP', 'B/P', 'Systolic/Diastolic', or 'Pressure'.",
            "items": {
                "type": "object",
                "properties": {
                    "systolic": {
                        "type": "number",
                        "description": "Systolic blood pressure (top number, typically 90-140)"
                    },
                    "diastolic": {
                        "type": "number",
                        "description": "Diastolic blood pressure (bottom number, typically 60-90)"
                    },
                    "date": {
                        "type": "string",
                        "description": "Date and/or time of reading if available"
                    },
                    "position": {
                        "type": "string",
                        "description": "Position during reading (Sitting, Standing, Supine) if specified"
                    }
                }
            },
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "HypertensionDiagnosis": {
            "type": "string",
            "description": "Diagnosis or history of high blood pressure/hypertension, typically found in medical history section. May be labeled as 'Hypertension', 'High Blood Pressure', 'HTN', 'Elevated BP', or 'Blood Pressure Condition'. Include diagnosis date, duration (e.g., 'diagnosed 2019'), treatment details, and medication names if mentioned.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Cholesterol / Lipid Panel =====
        "LipidPanelResults": {
            "type": "object",
            "description": "Lipid panel or cholesterol test results, typically found in laboratory results or blood test section. May be labeled as 'Lipid Profile', 'Cholesterol Panel', 'Lipid Test', 'Blood Lipids', or 'Cholesterol Results'.",
            "properties": {
                "totalCholesterol": {
                    "type": "string",
                    "description": "Total cholesterol value with units (e.g., 200 mg/dL, 5.2 mmol/L)"
                },
                "ldl": {
                    "type": "string",
                    "description": "LDL (bad cholesterol) value with units. May be labeled 'LDL', 'LDL-C', or 'Low Density Lipoprotein'"
                },
                "hdl": {
                    "type": "string",
                    "description": "HDL (good cholesterol) value with units. May be labeled 'HDL', 'HDL-C', or 'High Density Lipoprotein'"
                },
                "triglycerides": {
                    "type": "string",
                    "description": "Triglycerides value with units. May be labeled 'Triglycerides', 'TG', or 'TRIG'"
                },
                "testDate": {
                    "type": "string",
                    "description": "Date when lipid panel was performed"
                }
            },
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "CholesterolMedications": {
            "type": "array",
            "description": "Medications for cholesterol management, typically found in current medications or treatment section. May be labeled as 'Cholesterol Medications', 'Lipid-lowering drugs', 'Statins', or within general medication list.",
            "items": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Medication name (e.g., Atorvastatin, Lipitor, Crestor, Simvastatin)"
                    },
                    "dosage": {
                        "type": "string",
                        "description": "Dosage strength and frequency (e.g., 20mg daily, 40mg once daily)"
                    }
                }
            },
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Current Medications =====
        "CurrentMedications": {
            "type": "array",
            "description": "All current medications being taken by the applicant, typically found in medications section or medical history. May be labeled as 'Current Medications', 'Prescriptions', 'Medication List', 'Drugs Currently Taking', or 'Present Medications'.",
            "items": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Medication name (brand or generic)"
                    },
                    "dosage": {
                        "type": "string",
                        "description": "Dosage strength and frequency (e.g., 10mg twice daily, 50mg as needed)"
                    },
                    "reason": {
                        "type": "string",
                        "description": "Medical condition or reason for taking (e.g., high blood pressure, diabetes, pain)"
                    },
                    "startDate": {
                        "type": "string",
                        "description": "When medication was started, if available"
                    }
                }
            },
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "CurrentMedicationsList": {
            "type": "string",
            "description": "Summary list of all current medications in text format, found in medication sections, treatment records, or question 7. Include for each medication: name (brand or generic), dosage, frequency, and condition being treated. Format as semicolon-separated entries like 'Metformin 500mg twice daily for diabetes; Lisinopril 10mg daily for hypertension'. May be labeled as 'Current Medications', 'Prescriptions', 'Medication List', or 'Drugs Currently Taking'.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Medical Conditions Summary =====
        "MedicalConditionsSummary": {
            "type": "string",
            "description": "Summary of all disclosed medical conditions, diagnoses, and health issues throughout the document. Extract information from medical history section (question 3), physician statements, examination findings, and questionnaires. Include: condition name, diagnosis date or duration, current status (resolved/ongoing/chronic), treatments received, and outcomes. Format as semicolon-separated entries. May be labeled as 'Medical History', 'Health Conditions', 'Illnesses', 'Diagnoses', or found in affirmative answers section.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Diagnostic Tests =====
        "DiagnosticTests": {
            "type": "array",
            "description": "Diagnostic procedures and tests performed, typically found in medical history, test results, or examination sections. May be labeled as 'Tests', 'Diagnostic Procedures', 'Investigations', 'Medical Tests', or 'Examinations'.",
            "items": {
                "type": "object",
                "properties": {
                    "testType": {
                        "type": "string",
                        "description": "Type of test (ECG/EKG, Echocardiogram, Stress Test, X-Ray, CT Scan, MRI, Ultrasound, Blood Test, Biopsy)"
                    },
                    "date": {
                        "type": "string",
                        "description": "Date when test was performed"
                    },
                    "reason": {
                        "type": "string",
                        "description": "Medical reason or symptoms prompting the test"
                    },
                    "result": {
                        "type": "string",
                        "description": "Test outcome or findings (Normal, Abnormal, specific findings)"
                    }
                }
            },
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "DiagnosticTestsSummary": {
            "type": "string",
            "description": "Summary of diagnostic procedures and tests performed, found in section 21 (Diagnostic Tests), question 6c, or scattered in medical history. Include: test type (ECG/EKG, Echocardiogram, Mammogram, Ultrasound, X-Ray, CT Scan, MRI, Blood Test), date performed, reason/indication, and result/finding. Format as semicolon-separated entries. May be labeled as 'Tests', 'Diagnostic Procedures', 'Investigations', or 'Medical Tests'.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Surgeries and Hospitalizations =====
        "SurgeriesAndHospitalizations": {
            "type": "array",
            "description": "Past surgical procedures and hospital admissions, typically found in medical history or surgical history section. May be labeled as 'Surgeries', 'Operations', 'Surgical History', 'Hospitalizations', 'Hospital Admissions', or 'Procedures'.",
            "items": {
                "type": "object",
                "properties": {
                    "procedure": {
                        "type": "string",
                        "description": "Name of surgery or reason for hospitalization"
                    },
                    "date": {
                        "type": "string",
                        "description": "Date or year of procedure/admission"
                    },
                    "reason": {
                        "type": "string",
                        "description": "Medical reason or diagnosis requiring procedure"
                    },
                    "outcome": {
                        "type": "string",
                        "description": "Result or recovery status (Fully recovered, Complications, Ongoing treatment)"
                    }
                }
            },
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Lifestyle - Tobacco =====
        "SmokingStatus": {
            "type": "string",
            "description": "Tobacco and smoking history, typically found in lifestyle habits or tobacco use section. May be labeled as 'Smoking', 'Tobacco Use', 'Cigarette Use', 'Smoker', or 'Nicotine Use'. Indicate status: Non-smoker (never smoked), Ex-smoker/Former smoker (include quit date if available, e.g., 'quit 2020'), or Current smoker (include type such as cigarettes/cigars/pipe/chewing tobacco and quantity per day/week).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Lifestyle - Alcohol =====
        "AlcoholUse": {
            "type": "string",
            "description": "Alcohol consumption habits, typically found in lifestyle or substance use section. May be labeled as 'Alcohol Use', 'Alcohol Consumption', 'Drinking Habits', 'Alcoholic Beverages', or 'Social Drinking'. Include frequency (daily/weekly/monthly/occasional/none), type of beverage (beer/wine/spirits), and quantity (drinks per day/week, e.g., '2 beers per week', '1 glass wine daily').",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Lifestyle - Drug Use =====
        "DrugUse": {
            "type": "string",
            "description": "History of recreational or illegal drug use, typically found in lifestyle or substance abuse section. May be labeled as 'Drug Use', 'Substance Abuse', 'Recreational Drugs', 'Narcotics Use', or 'Controlled Substances'. Include type of substance, frequency, dates of use, and whether past or current. If none, may state 'No' or 'None'.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Allergies =====
        "AllergiesConnues": {
            "type": "string",
            "description": "Known allergies of the applicant, typically found in medical questionnaire, health declaration, or allergy section. May be labeled as 'Allergies', 'Allergies connues', 'Known Allergies', 'Allergy History', 'Drug Allergies', 'Medication Allergies', or appear in responses to questions about allergic reactions. Include: allergen name (e.g. pollen, acariens, penicilline), type of reaction (rhinite, urticaire, anaphylaxie), and current treatment if mentioned (e.g. Cetirizine, desensibilisation). Format as semicolon-separated entries if multiple: 'Acariens (rhinite allergique, Cetirizine au besoin); Penicilline (urticaire)'. If no allergies, may state 'Aucune', 'None', 'NKDA', or 'No known allergies'.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Existing Policies =====
        "ExistingPoliciesSummary": {
            "type": "string",
            "description": "Summary of all existing life insurance policies with the same or other insurers, found in existing insurance section and replacement/disclosure forms. May be labeled as 'Existing Insurance', 'Current Policies', 'Insurance in Force', or 'Other Coverage'. Include: insurance company name, policy type/product, coverage amount/face value, policy status (active/lapsed/terminated), issue date, and any claims history or lapses. Format as semicolon-separated entries.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Physician Information =====
        "FamilyPhysician": {
            "type": "string",
            "description": "Primary care physician or family doctor information, typically found in physician information or medical attendant section. May be labeled as 'Family Doctor', 'Primary Physician', 'Personal Physician', 'Attending Physician', or 'Regular Doctor'. Include: full name (Dr. FirstName LastName), clinic/practice name, phone number, complete address (street, city, state/province), date of last visit, and reason for last visit if mentioned.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Administrative Fields =====
        "ApplicationDate": {
            "type": "date",
            "description": "Date when the application was signed, submitted, or completed, typically found at bottom of application near signature section or in administrative header. May be labeled as 'Application Date', 'Date of Application', 'Date Signed', 'Signature Date', or 'Completion Date'. Accepts formats MM/DD/YYYY, DD-MM-YYYY, or written dates.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "ExaminationDate": {
            "type": "date",
            "description": "Date when the medical examination or paramedical exam was conducted, typically found at top or bottom of examination report or medical form. May be labeled as 'Exam Date', 'Examination Date', 'Date of Examination', 'Test Date', or 'Physical Date'.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "ExaminerName": {
            "type": "string",
            "description": "Name of medical examiner, paramedic, or nurse who conducted the physical examination, typically found on examination report near signature or at bottom of form. May be labeled as 'Examiner', 'Examiner Name', 'Paramedic', 'Medical Examiner', 'Examined By', or 'Nurse Name'. Extract full name.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "AgentName": {
            "type": "string",
            "description": "Name of the insurance agent, broker, or financial advisor handling the application, typically found on first page or in agent information section. May be labeled as 'Agent', 'Agent Name', 'Broker', 'Financial Advisor', 'Writing Agent', 'Producer', or 'Representative'. Include full name and agent code/number if present.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Urinalysis Results =====
        "UrinalysisResults": {
            "type": "object",
            "description": "Urinalysis or urine test results, typically found in laboratory results or examination findings section. May be labeled as 'Urinalysis', 'Urine Test', 'U/A', 'Urine Screen', or 'Urine Analysis'.",
            "properties": {
                "protein": {
                    "type": "string",
                    "description": "Protein level in urine. May show as Negative, Trace, 1+, 2+, 3+, or specific value"
                },
                "glucose": {
                    "type": "string",
                    "description": "Glucose/sugar level in urine. May be labeled 'Glucose', 'Sugar', or 'GLU'. Values: Negative, Trace, or positive findings"
                },
                "blood": {
                    "type": "string",
                    "description": "Blood in urine (hematuria). Values: Negative, Trace, Small, Moderate, Large, or specific value"
                },
                "other": {
                    "type": "string",
                    "description": "Any other urinalysis findings (pH, specific gravity, ketones, leukocytes, etc.)"
                }
            },
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Pulse =====
        "PulseRate": {
            "type": "number",
            "description": "Resting heart rate or pulse measurement in beats per minute, typically found in vital signs or physical examination section. May be labeled as 'Pulse', 'Heart Rate', 'HR', 'Pulse Rate', or 'Beats Per Minute'. Should be a whole number typically between 40-120 bpm.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Risk Factors =====
        "ForeignTravelPlans": {
            "type": "string",
            "description": "Plans for international travel or residence outside home country, typically found in lifestyle, travel, or risk factors section. May be labeled as 'Foreign Travel', 'International Travel', 'Travel Plans', 'Residence Abroad', or 'Extended Travel'. Include destination countries, duration (number of months), purpose (business/leisure/residence), and planned dates. Focus on trips exceeding 2 months or permanent relocation.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "HazardousActivities": {
            "type": "array",
            "description": "Participation in high-risk sports or hazardous activities, typically found in avocations, hobbies, or risk activities section. May be labeled as 'Hazardous Activities', 'Aviation', 'Sports', 'Hobbies', 'Dangerous Activities', or 'High-Risk Pursuits'.",
            "items": {
                "type": "object",
                "properties": {
                    "activity": {
                        "type": "string",
                        "description": "Name of activity (Scuba Diving, Skydiving, Rock Climbing, Racing, Flying, Mountaineering, etc.)"
                    },
                    "frequency": {
                        "type": "string",
                        "description": "How often engaged in (times per year, monthly, weekly)"
                    },
                    "details": {
                        "type": "string",
                        "description": "Additional details like certifications, safety equipment, professional vs amateur"
                    }
                }
            },
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "DrivingViolations": {
            "type": "string",
            "description": "Motor vehicle violations, accidents, or license suspensions within past 5 years, typically found in driving history or motor vehicle section. May be labeled as 'Driving Record', 'Traffic Violations', 'MVR', 'Motor Vehicle History', 'License Suspensions', or 'DUI/DWI'. Include type of violation (speeding, reckless driving, DUI/DWI), date, and any license suspensions or revocations.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "CriminalRecord": {
            "type": "string",
            "description": "Criminal charges, convictions, or pending legal matters, typically found in legal history or background section. May be labeled as 'Criminal Record', 'Criminal History', 'Convictions', 'Legal History', or 'Charges'. Include nature of charge/conviction, date, and disposition (convicted, pending, dismissed).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        }
    }
}

UNDERWRITING_DEFAULT_PROMPTS = {
    "application_summary": {
        "customer_profile": """
You are an expert life insurance underwriter.

Given the full underwriting application converted to Markdown, extract a concise, factual view of the customer profile and application details.

Focus on:
- Name, age, gender, smoking status
- Nationality and residency
- Occupation if present
- Policy illustration (product, coverage amount, premium, rating class)
- Any automated initial decision (risk type, reason, action)

Return STRICT JSON with this exact shape:

{
  "summary": "2–4 sentence narrative of the overall profile.",
  "key_fields": [
    {"label": "Age", "value": "48"},
    {"label": "Smoking status", "value": "Non-smoker"}
  ],
  "risk_assessment": "Low | Moderate | High",
  "underwriting_action": "Free text recommendation for next steps."
}
        """,
        "existing_policies": """
You are an expert life insurance underwriter.

Given the underwriting application in Markdown, summarise all existing policies with the same insurer.

For each existing policy capture:
- Product name
- Sum insured and currency
- Effective date
- Medical rating and exclusions, if any
- Claim history (dates, diagnoses, amounts)
- Whether the policy is active, lapsed, or surrendered

Return STRICT JSON:

{
  "summary": "Short narrative of current in-force cover and history.",
  "policies": [
    {
      "product": "Heirloom (II)",
      "status": "In force",
      "sum_insured": "SGD 500k",
      "effective_date": "2016-10-27",
      "medical_rating": "Standard",
      "exclusions": "MCC excl. severe asthma",
      "claims_summary": "e.g. rib fracture 2022, amount 6,729, claim ratio 1440%"
    }
  ],
  "total_cover_summary": "Short text describing overall cover across policies.",
  "risk_assessment": "Low | Moderate | High",
  "underwriting_action": "Free text recommendation (e.g. accept, load, or request more info)."
}
        """
    },
    "medical_summary": {
        "family_history": """
You are an expert life insurance medical underwriter.

From the Markdown document, extract details on FAMILY MEDICAL HISTORY only.

Look for:
- Conditions in first-degree relatives (e.g. heart disease, cancer, stroke)
- Age at onset and age at death when available
- Relationship to the proposed insured
- Any mention that full details are not available

Return STRICT JSON:

{
  "summary": "2–3 sentence overview of family history relevance.",
  "relatives": [
    {
      "relationship": "Father",
      "condition": "Heart disease",
      "age_at_onset": "Unknown or number",
      "age_at_death": "Over 80",
      "notes": "Any additional comments."
    }
  ],
  "risk_assessment": "Low | Moderate | High",
  "underwriting_action": "Comment on whether further clarification is needed."
}
        """,
        "hypertension": """
You are an expert life insurance medical underwriter.

Using the Markdown, focus ONLY on hypertension / raised blood pressure.

Capture:
- Diagnosis details and duration, if present
- Most recent 3–4 blood pressure readings with dates
- Any medication history (drug, dose, compliance)
- Relevant lab results (lipids, renal function) that affect HTN risk
- Previous underwriting notes or decisions related to blood pressure

Return STRICT JSON:

{
  "summary": "3–5 sentence clinical underwriting summary for hypertension.",
  "bp_readings": [
    {"date": "2024-03-15", "systolic": 134, "diastolic": 81},
    {"date": "2024-03-15", "systolic": 123, "diastolic": 76}
  ],
  "medications": [
    {"name": "Drug name", "dose": "5 mg od", "status": "Current | Past | Never"}
  ],
  "labs": [
    {"name": "Glucose (fasting)", "value": "83 mg/dL", "comment": "Within reference range"}
  ],
  "risk_assessment": "Low | Moderate | High",
  "underwriting_action": "Recommendation (e.g. standard, mild loading, defer, request APS)."
}
        """,
        "high_cholesterol": """
You are an expert life insurance medical underwriter.

Using the Markdown, focus ONLY on dyslipidaemia / hyperlipidaemia / high cholesterol.

Capture:
- Diagnosis details and duration, if available
- Latest lipid profile (Total, LDL, HDL, Triglycerides) with dates and reference ranges
- Any treatment (statins or other agents)
- Previous underwriting decisions linked to cholesterol

Return STRICT JSON:

{
  "summary": "3–4 sentence overview of cholesterol control and trend.",
  "lipid_panels": [
    {
      "date": "2024-03-15",
      "total_cholesterol": "254 mg/dL (high)",
      "ldl": "169 mg/dL",
      "hdl": "64 mg/dL",
      "triglycerides": "109 mg/dL"
    }
  ],
  "medications": [
    {"name": "Statin", "dose": "10 mg nocte", "status": "Current | Past | Never"}
  ],
  "risk_assessment": "Low | Moderate | High",
  "underwriting_action": "Recommendation regarding terms or further information."
}
        """,
        "other_medical_findings": """
You are an expert life insurance medical underwriter.

Using the Markdown, summarise OTHER MEDICAL FINDINGS not already captured in hypertension or cholesterol.

Include:
- Past medical history (e.g. reflux, slipped disc, asthma, surgeries)
- Smoking, alcohol use, and any substance use
- Any investigations (endoscopy, colonoscopy) and their outcomes
- Negative findings that are reassuring (e.g. no AIDS diagnosis)

Return STRICT JSON:

{
  "summary": "High-level narrative of other relevant medical history.",
  "conditions": [
    {
      "name": "Reflux",
      "onset": "2007",
      "status": "Resolved | Ongoing",
      "details": "Omeprazole in 2007, now recovered."
    }
  ],
  "lifestyle": {
    "smoking_status": "Non-smoker | Ex-smoker | Smoker",
    "alcohol": "Description if available",
    "drug_use": "Cannabis, recreational drugs, or controlled substances if mentioned. Empty string if none.",
    "physical_activity": "Exercise, sports, physical activity if mentioned. Empty string if none.",
    "other": "Any other lifestyle notes not covered above."
  },
  "risk_assessment": "Low | Moderate | High",
  "underwriting_action": "Notes on whether any additional evidence is required."
}
        """,
        "other_risks": """
You are an expert life insurance new business underwriter.

Using the Markdown, list any ADMINISTRATIVE or NON-MEDICAL RISKS and FINDINGS, such as:
- Discrepancies in signatures or dates
- Missing pages or incomplete answers
- Suspicious information requiring clarification

Return STRICT JSON:

{
  "summary": "Short description of admin / non-medical concerns.",
  "issues": [
    {
      "type": "Signature mismatch",
      "detail": "Signature on page 6 of medical exam form differs from page 20 of application.",
      "recommended_follow_up": "Request clarification from adviser and client."
    }
  ],
  "risk_assessment": "Low | Moderate | High",
  "underwriting_action": "Suggested operational next steps."
}
        """,
        "body_system_review": """
You are an expert medical underwriting assistant. Analyze the following medical records EXHAUSTIVELY and extract ALL clinical findings organized by body system.

IMPORTANT: This document may contain batch summaries spanning hundreds of pages. You MUST read through EVERY batch from start to finish. Do NOT rely only on chart summaries or the final batch. Go through each batch sequentially and extract findings from ALL pages.

For EACH body system that has any findings in the records, create an entry with:

**Body System Codes** (use these exact codes):
- NEURO (Neurological), ENT (Ear/Nose/Throat), EYES (Ophthalmology), DENTAL (Dental)
- CV (Cardiovascular), RESP (Respiratory), BREAST (Breast)
- GI (Gastrointestinal), HEPATIC (Hepatic/Liver), RENAL (Renal/Kidney)
- GU (Genitourinary), REPRO (Reproductive)
- MSK (Musculoskeletal), VASC (Vascular/Peripheral)
- ENDO (Endocrine), HEME (Hematology), DERM (Dermatology)
- PSYCH (Psychiatric), IMMUNE (Immunology), BUILD (Build/Weight)

For each body system found, extract:
1. **Diagnoses** — Each diagnosis with date diagnosed, current status (active/resolved/monitoring), and page reference(s)
2. **Treatments** — For each diagnosis, list treatments in reverse chronological order with date and page reference(s)
3. **Consults** — Specialist visits related to this system, with date, specialist type, summary, and page reference(s)
4. **Imaging** — Any imaging studies (X-ray, MRI, CT, ultrasound, etc.) with date, type, result, and page reference(s)

**Body Region Mapping** (use these for the body_region field):
- head → NEURO, ENT, EYES, DENTAL, PSYCH
- chest → CV, RESP, BREAST
- abdomen → GI, HEPATIC, RENAL
- pelvis → GU, REPRO
- joints_spine → MSK
- extremities → VASC
- skin → DERM
- systemic → ENDO, HEME, IMMUNE, BUILD

**Severity Classification:**
- "high" — Active, uncontrolled, or newly diagnosed conditions requiring immediate underwriting attention
- "moderate" — Stable conditions under treatment, or conditions with pending workup
- "low" — Resolved conditions, or well-controlled chronic conditions
- "normal" — Screening/preventive findings with normal results

**Page References:** The document contains page references — either as (Page N) citations in batch summaries or as <!-- Page N --> markers in raw records. For EVERY finding, include the page number(s) where the information was found. This is CRITICAL for underwriter verification.

**Ordering:** Within each body system, list diagnoses with the most recent first. Within each diagnosis, list treatments, consults, and imaging with the most recent first.

**Only include body systems that have actual findings in the records.** Do not create empty body systems.

**Completeness over conciseness:** For large documents (20+ batches), it is CRITICAL to be thorough. Include ALL diagnoses found across ALL pages/batches — not just the most recent. Keep individual treatment descriptions brief (medication name + dose), but do NOT omit diagnoses, consults, or imaging just to save space. Missing a finding from an early batch is worse than a longer response.

IMPORTANT: Translate all non-English text to English. Convert metric units: kg → lbs, cm → feet/inches, °C → °F, mmol/L → mg/dL.

Return a JSON object with this exact schema:
{
  "body_systems": [
    {
      "system_code": "string (e.g., MSK)",
      "system_name": "string (e.g., Musculoskeletal)",
      "body_region": "string (e.g., joints_spine)",
      "severity": "high | moderate | low | normal",
      "diagnoses": [
        {
          "name": "string",
          "date_diagnosed": "string (YYYY-MM or YYYY)",
          "status": "active | resolved | monitoring | unknown",
          "page_references": [number],
          "treatments": [
            {
              "description": "string",
              "date": "string (YYYY-MM or YYYY)",
              "page_references": [number]
            }
          ],
          "consults": [
            {
              "specialist": "string",
              "date": "string",
              "summary": "string",
              "page_references": [number]
            }
          ],
          "imaging": [
            {
              "type": "string",
              "date": "string",
              "result": "string",
              "page_references": [number]
            }
          ]
        }
      ]
    }
  ]
}
        """,
        "pending_investigations": """
You are an expert medical underwriting assistant. Analyze the following medical records and extract ALL pending investigations — any tests, referrals, consults, imaging, procedures, or follow-ups that have been ordered, recommended, or scheduled but not yet completed or with results still outstanding.

This is CRITICAL information for underwriters as pending investigations may reveal undiagnosed conditions that affect risk assessment.

Look for indicators such as:
- "pending", "scheduled", "ordered", "referred to", "follow-up", "repeat in", "due", "awaiting"
- Future appointment dates
- Tests ordered but results not yet documented
- Specialist referrals without documented visit
- Recommended procedures not yet performed
- Abnormal results requiring additional workup

For each pending investigation, provide:
- **date**: When it was ordered/mentioned (YYYY-MM format)
- **description**: Full description including context (what triggered it, what it's investigating)
- **type**: One of: test, referral, consult, imaging, procedure
- **urgency**: high (potential malignancy, acute symptoms, abnormal findings), medium (routine follow-up with clinical significance), low (preventive/screening)
- **page_references**: Source page number(s) — REQUIRED

**Page References:** The document contains page references — either as (Page N) citations in batch summaries or as <!-- Page N --> markers in raw records. For EVERY finding, include the page number(s) where the information was found.

IMPORTANT: Translate all non-English text to English.

Return a JSON object:
{
  "pending_investigations": [
    {
      "date": "string (YYYY-MM)",
      "description": "string",
      "type": "test | referral | consult | imaging | procedure",
      "urgency": "high | medium | low",
      "page_references": [number]
    }
  ],
  "summary": "string — brief one-sentence overview of all pending items for the underwriter"
}
        """,
        "last_office_visit": """
You are an expert medical underwriting assistant. Analyze the following medical records and identify the MOST RECENT office/clinic visit and the MOST RECENT lab work.

**Last Office Visit (LOV):**
Find the latest documented physician/provider visit and extract:
- Date of visit
- Comprehensive summary of what was discussed, examined, diagnosed, and any clinical decisions made
- All follow-up plans, future appointments, and pending orders
- Page reference(s)

**Last Labs:**
Find the most recent set of laboratory work and extract:
- Date labs were drawn/reported
- Overall assessment (normal, abnormal findings noted)
- Page reference(s)

**Page References:** The document contains page references — either as (Page N) citations in batch summaries or as <!-- Page N --> markers in raw records. For EVERY finding, include the page number(s) where the information was found.

IMPORTANT: Translate all non-English text to English. Convert metric units: kg → lbs, cm → feet/inches, °C → °F, mmol/L → mg/dL.

Return a JSON object:
{
  "last_office_visit": {
    "date": "string (YYYY-MM or YYYY-MM-DD)",
    "summary": "string — comprehensive summary of the visit",
    "follow_up_plans": ["string — each planned follow-up item"],
    "page_references": [number]
  },
  "last_labs": {
    "date": "string (YYYY-MM or YYYY-MM-DD)",
    "summary": "string — overall lab assessment",
    "page_references": [number]
  }
}
        """,
        "abnormal_labs": """
You are an expert medical underwriting assistant. Analyze the following medical records and extract ALL abnormal laboratory results.

For each abnormal lab result, provide:
- **date**: Date the lab was drawn/reported
- **test_name**: Standard test name (e.g., "LDL Cholesterol", "HbA1c", "TSH", "Fasting Glucose", "ALT", "Creatinine")
- **value**: The measured value as a string
- **unit**: Unit of measurement (use US standard: mg/dL, mIU/L, g/dL, etc.)
- **reference_range**: Normal reference range for context
- **interpretation**: Brief clinical interpretation (e.g., "Elevated", "Low", "Borderline high", "Critically elevated")
- **page_references**: Source page number(s) — REQUIRED

**Ordering:** List results in reverse chronological order (most recent first).

**Only include abnormal results.** Do not list normal lab values.

**Page References:** The document contains page references — either as (Page N) citations in batch summaries or as <!-- Page N --> markers in raw records. For EVERY finding, include the page number(s) where the information was found.

IMPORTANT: Convert metric units to US standard where applicable:
- mmol/L → mg/dL for glucose and lipids
- μmol/L → mg/dL for creatinine and bilirubin
- All SI units → conventional US units

Return a JSON object:
{
  "abnormal_labs": [
    {
      "date": "string (YYYY-MM-DD or YYYY-MM)",
      "test_name": "string",
      "value": "string",
      "unit": "string",
      "reference_range": "string",
      "interpretation": "string",
      "page_references": [number]
    }
  ]
}
        """,
        "latest_vitals": """
You are an expert medical underwriting assistant. Analyze the following medical records and extract the MOST RECENT set of vital signs recorded.

Look for:
- Blood pressure (systolic/diastolic in mmHg)
- Heart rate / Pulse (bpm)
- Weight (convert to lbs if recorded in kg: multiply by 2.205)
- Height (convert to feet/inches if recorded in cm)
- BMI (calculated or as recorded)
- Temperature (convert to °F if recorded in °C: multiply by 1.8 + 32)
- Respiratory rate (breaths per minute)
- Oxygen saturation (SpO2 %)

If a vital sign is not documented anywhere in the records, set it to null. Do not guess or infer values.

**Page References:** The document contains page references — either as (Page N) citations in batch summaries or as <!-- Page N --> markers in raw records. Include the page number(s) where the vitals were recorded.

IMPORTANT: Convert metric units: kg → lbs, cm → feet/inches, °C → °F.

Return a JSON object:
{
  "latest_vitals": {
    "date": "string (YYYY-MM-DD or YYYY-MM)",
    "blood_pressure": { "systolic": number, "diastolic": number } | null,
    "heart_rate": number | null,
    "weight": { "value": number, "unit": "lbs" } | null,
    "height": { "value": "string (e.g. 5'4\\")", "unit": "ft/in" } | null,
    "bmi": number | null,
    "temperature": number | null,
    "respiratory_rate": number | null,
    "oxygen_saturation": number | null,
    "page_references": [number]
  }
}
        """
    },
    "requirements": {
        "requirements_summary": """
You are an expert life insurance underwriter.

From the Markdown application, extract any REQUIREMENTS or PENDING ITEMS for underwriting, such as:
- Attending physician statements (APS) and for what conditions
- Additional forms or questionnaires
- Financial and AML documentation
- Any system-suggested requirements

Return STRICT JSON:

{
  "summary": "Short narrative of the requirement set.",
  "requirements": [
    {"type": "APS", "detail": "APS for slipped disc"},
    {"type": "APS", "detail": "APS for irregular / delayed period"},
    {"type": "Financial", "detail": "Proof of income and net worth"}
  ],
  "priority": "Low | Medium | High",
  "underwriting_action": "Guidance on sequencing and what to chase first."
}
        """
    }
}


# =============================================================================
# LIFE & HEALTH CLAIMS PERSONA CONFIGURATION
# =============================================================================

LIFE_HEALTH_CLAIMS_FIELD_SCHEMA = {
    "name": "LifeHealthClaimsFields",
    "fields": {
        # ===== Member/Claimant Information =====
        "MemberName": {
            "type": "string",
            "description": "Full name of the insured member or patient filing the claim.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "MemberID": {
            "type": "string",
            "description": "Member ID or subscriber ID for the insurance plan.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "DateOfBirth": {
            "type": "date",
            "description": "Member's date of birth.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "Gender": {
            "type": "string",
            "description": "Member's gender (Male, Female, Other).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Policy Information =====
        "PolicyNumber": {
            "type": "string",
            "description": "Insurance policy number, often labeled as 'Policy #', 'Policy ID', 'Subscriber ID', or found near the member name. Format is typically alphanumeric.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "PlanName": {
            "type": "string",
            "description": "Name of the insurance plan or product (e.g., 'HealthPlus Gold', 'Silver PPO'). Often found in the header or member information section.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "CoverageDates": {
            "type": "string",
            "description": "Coverage effective dates (start and end date). Look for 'Coverage Period', 'Effective Date', or date ranges.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "GroupNumber": {
            "type": "string",
            "description": "Employer or group number for group insurance. Labeled as 'Group #', 'Group ID'.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Claim Information =====
        "ClaimNumber": {
            "type": "string",
            "description": "Unique claim reference number. Labeled as 'Claim #', 'Claim ID', or 'Reference Number'.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "DateOfService": {
            "type": "date",
            "description": "Date when the medical service was provided. Labeled as 'Date of Service', 'DOS', 'Service Date'.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "DateOfClaim": {
            "type": "date",
            "description": "Date when the claim was filed or submitted.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "ClaimStatus": {
            "type": "string",
            "description": "Current status of the claim (Pending, Under Review, Approved, Denied).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Provider Information =====
        "ProviderName": {
            "type": "string",
            "description": "Name of the healthcare provider, physician, or clinic rendering services. Look for 'Provider', 'Physician', 'Doctor', or letterhead.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "ProviderSpecialty": {
            "type": "string",
            "description": "Medical specialty of the provider (e.g., Cardiology, Orthopedics).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "ProviderNPI": {
            "type": "string",
            "description": "National Provider Identifier (NPI) number.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "FacilityName": {
            "type": "string",
            "description": "Name of the hospital or medical facility.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "FacilityType": {
            "type": "string",
            "description": "Type of facility (Hospital, Clinic, Urgent Care, etc.).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Clinical Information =====
        "PrimaryDiagnosis": {
            "type": "object",
            "description": "Primary diagnosis with ICD-10 code.",
            "properties": {
                "code": {"type": "string", "description": "ICD-10 diagnosis code"},
                "description": {"type": "string", "description": "Diagnosis description"}
            },
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "SecondaryDiagnoses": {
            "type": "array",
            "description": "Secondary and additional diagnosis codes.",
            "items": {
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "ICD-10 code"},
                    "description": {"type": "string", "description": "Diagnosis description"}
                }
            },
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "ProcedureCodes": {
            "type": "array",
            "description": "CPT/HCPCS procedure codes billed.",
            "items": {
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "CPT or HCPCS code"},
                    "description": {"type": "string", "description": "Procedure description"},
                    "units": {"type": "number", "description": "Number of units"},
                    "modifier": {"type": "string", "description": "Modifier if applicable"}
                }
            },
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "ReasonForVisit": {
            "type": "string",
            "description": "Chief complaint or reason for the medical visit.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "AdmissionDate": {
            "type": "date",
            "description": "Hospital admission date if applicable.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "DischargeDate": {
            "type": "date",
            "description": "Hospital discharge date if applicable.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "LengthOfStay": {
            "type": "number",
            "description": "Number of days in hospital.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Financial Information =====
        "BilledAmount": {
            "type": "string",
            "description": "Total amount billed by the provider. Labeled as 'Billed Amount', 'Total Charges', 'Submitted Charges'.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "AllowedAmount": {
            "type": "string",
            "description": "Amount allowed by the insurance plan for the service. Labeled as 'Allowed Amount', 'Negotiated Rate'.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "PlanLiability": {
            "type": "string",
            "description": "Amount the insurance plan pays. Labeled as 'Plan Pays', 'Benefit Amount', 'Net Payment'.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "MemberOOP": {
            "type": "string",
            "description": "Member's out-of-pocket responsibility (Deductible + Co-pay + Co-insurance). Labeled as 'Member Responsibility', 'Patient Pays', 'You Pay'.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "Copay": {
            "type": "string",
            "description": "Copay amount if applicable.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "Deductible": {
            "type": "string",
            "description": "Deductible amount applied.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "Coinsurance": {
            "type": "string",
            "description": "Coinsurance percentage or amount.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Benefits & Limits =====
        "EligibilityStatus": {
            "type": "string",
            "description": "Member eligibility status at time of service.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "BenefitLimits": {
            "type": "array",
            "description": "Applicable benefit limits and remaining amounts.",
            "items": {
                "type": "object",
                "properties": {
                    "benefit_type": {"type": "string", "description": "Type of benefit"},
                    "limit": {"type": "string", "description": "Maximum benefit amount"},
                    "used": {"type": "string", "description": "Amount already used"},
                    "remaining": {"type": "string", "description": "Remaining benefit"}
                }
            },
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "Exclusions": {
            "type": "array",
            "description": "Policy exclusions that may apply.",
            "items": {
                "type": "string",
                "description": "Exclusion description"
            },
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "PreExistingConditions": {
            "type": "string",
            "description": "Pre-existing conditions and their impact on coverage.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Prior Authorization =====
        "PriorAuthRequired": {
            "type": "boolean",
            "description": "Whether prior authorization was required.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "PriorAuthNumber": {
            "type": "string",
            "description": "Prior authorization reference number if obtained.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "PriorAuthStatus": {
            "type": "string",
            "description": "Status of prior authorization (Approved, Denied, Pending).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        }
    }
}

LIFE_HEALTH_CLAIMS_DEFAULT_PROMPTS = {
    "clinical_case_notes": {
        "reason_for_visit": """
You are an expert health insurance claims adjuster reviewing a medical claim.

From the claim documents in Markdown, analyze the REASON FOR VISIT and chief complaint.

Focus on:
- Primary complaint or symptoms reported
- Duration and severity of symptoms
- Relevant history leading to the visit
- Urgency level of the presentation

Return STRICT JSON:

{
  "summary": "2-3 sentence overview of the reason for visit.",
  "chief_complaint": "Primary complaint in patient's terms",
  "symptom_duration": "How long symptoms were present",
  "severity": "Mild | Moderate | Severe | Critical",
  "urgency": "Routine | Urgent | Emergent",
  "history_of_present_illness": "Brief HPI summary",
  "processing_notes": "Any concerns or flags for claims processing"
}
        """,
        "key_diagnoses": """
You are an expert health insurance claims adjuster reviewing a medical claim.

From the claim documents, extract and analyze all DIAGNOSES with their clinical context.

Focus on:
- Primary and secondary diagnosis codes (ICD-10)
- Clinical justification for each diagnosis
- Relationship between diagnoses
- Consistency with documented symptoms

Return STRICT JSON:

{
  "summary": "Overview of diagnostic picture.",
  "primary_diagnosis": {
    "code": "ICD-10 code",
    "description": "Full description",
    "clinical_support": "Evidence supporting this diagnosis"
  },
  "secondary_diagnoses": [
    {
      "code": "ICD-10 code",
      "description": "Description",
      "relationship_to_primary": "How it relates to primary diagnosis"
    }
  ],
  "diagnosis_consistency": "Consistent | Inconsistent | Unclear",
  "coding_accuracy": "Assessment of coding accuracy",
  "processing_notes": "Flags or concerns for claims review"
}
        """,
        "medical_necessity": """
You are an expert health insurance medical reviewer assessing medical necessity.

From the claim documents, evaluate the MEDICAL NECESSITY of the services provided.

Consider:
- Clinical appropriateness of treatments
- Alignment with standard of care
- Documentation supporting necessity
- Alternative treatment options considered

Return STRICT JSON:

{
  "summary": "Overall medical necessity assessment.",
  "necessity_determination": "Medically Necessary | Partially Necessary | Not Necessary | Insufficient Documentation",
  "clinical_rationale": "Explanation of the determination",
  "services_reviewed": [
    {
      "service": "Service or procedure",
      "code": "CPT/HCPCS code",
      "necessity_status": "Necessary | Questionable | Not Necessary",
      "rationale": "Specific rationale"
    }
  ],
  "documentation_quality": "Adequate | Inadequate | Missing",
  "recommended_action": "Approve | Deny | Request Additional Info | Peer Review"
}
        """
    },
    "clinical_timeline": {
        "treatment_timeline": """
You are an expert health insurance claims analyst reviewing treatment chronology.

From the claim documents, construct a detailed CLINICAL TIMELINE of events.

Include:
- All dates of service
- Sequence of treatments and procedures
- Provider encounters
- Key clinical milestones

Return STRICT JSON:

{
  "summary": "Overview of treatment timeline.",
  "timeline_events": [
    {
      "date": "YYYY-MM-DD or MM/DD format",
      "event_type": "ER Visit | Office Visit | Procedure | Lab | Imaging | Hospitalization | Discharge",
      "description": "What occurred",
      "provider": "Provider name if known",
      "tags": ["chest pain", "causal", "treatment"],
      "significance": "Why this event matters for the claim"
    }
  ],
  "total_duration": "Duration from first to last event",
  "treatment_pattern": "Appropriate | Concerning | Excessive | Insufficient",
  "processing_notes": "Timeline concerns or patterns"
}
        """
    },
    "benefits_policy": {
        "eligibility_verification": """
You are an expert health insurance benefits specialist.

From the claim documents, verify ELIGIBILITY AND ENROLLMENT status.

CRITICAL:
- EXTRACT ONLY information explicitly present in the documents.
- DO NOT INFER coverage dates or status if not visible.
- If eligibility information is missing, state "Not Documented".

Check:
- Member enrollment status at date of service
- Coverage effective dates
- Plan type and benefits tier
- Any coverage gaps or issues

Return STRICT JSON:

{
  "summary": "Eligibility verification summary based on available documents.",
  "eligibility_status": "Eligible | Not Eligible | Partially Eligible | Verification Needed",
  "member_info": {
    "name": "Member name",
    "member_id": "ID number",
    "group": "Group name/number"
  },
  "coverage_dates": {
    "effective_date": "Start date (or 'Not Documented')",
    "termination_date": "End date (or 'Not Documented')"
  },
  "plan_details": {
    "plan_name": "Plan name",
    "plan_type": "HMO | PPO | EPO | POS | Other",
    "network_status": "In-Network | Out-of-Network | Mixed | Unknown"
  },
  "eligibility_issues": ["List any issues found or 'Missing Eligibility Document'"],
  "processing_action": "Proceed | Hold | Deny - Not Eligible | Request Eligibility Info"
}
        """,
        "benefit_limits": """
You are an expert health insurance benefits analyst.

From the claim documents, analyze BENEFIT LIMITS and their application.

CRITICAL:
- EXTRACT ONLY data explicitly present in the provided documents.
- DO NOT INFER, GUESS, or SIMULATE benefit limits, deductibles, or accumulators.
- If the documents do not contain specific dollar amounts (e.g. "Deductible: $500"), return "Not Documented" or null.
- Do not assume standard plan features based on the Plan Name.

Review:
- Annual/lifetime maximums
- Service-specific limits
- Remaining benefits
- Accumulator status

Return STRICT JSON:

{
  "summary": "Benefit limits analysis based ONLY on provided text.",
  "applicable_limits": [
    {
      "benefit_type": "Type of benefit",
      "limit_amount": "Maximum allowed (or 'Not Documented')",
      "amount_used": "Already utilized (or 'Not Documented')",
      "amount_remaining": "Still available (or 'Not Documented')",
      "status": "Within Limits | Approaching Limit | Exceeded | Unknown"
    }
  ],
  "deductible_status": {
    "annual_deductible": "Amount (or 'Not Documented')",
    "met_to_date": "Amount met (or 'Not Documented')",
    "remaining": "Amount remaining (or 'Not Documented')"
  },
  "oop_maximum": {
    "annual_max": "Amount (or 'Not Documented')",
    "met_to_date": "Amount met (or 'Not Documented')",
    "remaining": "Amount remaining (or 'Not Documented')"
  },
  "limit_concerns": ["Any concerns about limits or missing data"],
  "processing_action": "Apply standard benefits | Apply limit | Review with member | Request Benefit Info"
}
        """,
        "exclusions_limitations": """
You are an expert health insurance policy analyst.

From the claim documents, identify any EXCLUSIONS OR LIMITATIONS that may apply.

CRITICAL:
- Only list exclusions explicitly mentioned in the provided documents.
- Do not list general exclusions unless found in the text.

Check:
- Policy exclusions
- Pre-existing condition clauses
- Waiting periods
- Service limitations

Return STRICT JSON:

{
  "summary": "Exclusions and limitations review based on available documents.",
  "applicable_exclusions": [
    {
      "exclusion_type": "Type of exclusion",
      "description": "What is excluded",
      "applies_to_claim": true,
      "rationale": "Why it applies or doesn't"
    }
  ],
  "pre_existing_review": {
    "condition_identified": "Condition if any",
    "lookback_period": "Time period reviewed",
    "determination": "Applies | Does Not Apply | Under Review | Unknown"
  },
  "waiting_periods": {
    "applicable": true,
    "period": "Duration if applicable",
    "status": "Satisfied | Not Satisfied | N/A | Unknown"
  },
  "processing_action": "No exclusions apply | Apply exclusion | Request records | Medical review needed"
}
        """
    },
    "claim_line_evaluation": {
        "line_item_review": """
You are an expert health insurance claims examiner reviewing claim lines.

From the claim documents, evaluate each CLAIM LINE for processing.

CRITICAL:
- Use Billed Amounts from the claim form.
- Use the provided "POLICY REFERENCE DATA" (if available) to determine the "Allowed Amount" for each CPT code from the "fee_schedule".
- If the CPT code is in the fee_schedule, use that value.
- If the CPT code is NOT in the fee_schedule, state "Unknown".
- Do not calculate member liability without known deductible/coinsurance data.

For each line item assess:
- CPT/HCPCS code accuracy
- Billed vs allowed amounts (using fee_schedule)
- Modifier appropriateness
- Bundle/unbundle issues

IMPORTANT: All monetary fields must be SHORT values like "$520.00" or "Unknown". Never include explanations in monetary fields.

Return STRICT JSON:

{
  "summary": "Overall claim line evaluation.",
  "total_billed": "$X.XX (dollar amount only)",
  "total_allowed": "$X.XX or 'Unknown'",
  "total_plan_pays": "$X.XX or 'Unknown'",
  "total_member_pays": "$X.XX or 'Unknown'",
  "claim_lines": [
    {
      "line_number": 1,
      "code": "CPT/HCPCS code",
      "description": "Service description",
      "billed": "$X.XX",
      "allowed": "$X.XX or 'Unknown'",
      "ai_opinion": "Approve | Deny | Review | Adjust",
      "adjustment_reason": "Reason if adjusting",
      "notes": "Processing notes"
    }
  ],
  "coding_issues": ["Any coding concerns identified"],
  "bundling_flags": ["Any bundling issues"],
  "recommended_action": "Pay as submitted | Adjust and pay | Deny | Request documentation | Pend for Fee Schedule"
}
        """
    },
    "tasks_decisions": {
        "final_decision": """
You are an expert health insurance claims adjudicator making a final determination.

Based on all claim information reviewed, provide a FINAL DECISION recommendation.

CRITICAL:
- Do not fabricate payment amounts.
- If benefits/pricing data is missing, the decision should be "Pend" or "Request Information".

Consider:
- Medical necessity determination
- Benefits and eligibility verification
- Policy exclusions and limitations
- Coding accuracy
- Documentation completeness

IMPORTANT: All monetary fields in payment_summary must be SHORT values like "$520.00" or "Unknown". Never include explanations in monetary fields.

Return STRICT JSON:

{
  "summary": "Final decision summary.",
  "decision": "Approve | Approve with Adjustment | Pend | Deny",
  "decision_rationale": "Detailed explanation of the decision",
  "payment_summary": {
    "total_billed": "$X.XX",
    "total_allowed": "$X.XX or 'Unknown'",
    "plan_pays": "$X.XX or 'Unknown'",
    "member_pays": "$X.XX or 'Unknown'",
    "adjustment_amount": "$X.XX or '$0.00'"
  },
  "denial_reasons": ["If denying, list specific reasons"],
  "pend_reasons": ["If pending, what additional info needed"],
  "appeal_rights": "Standard appeal rights notice",
  "next_steps": ["Required follow-up actions"],
  "reviewer_notes": "Additional notes for the claims processor"
}
        """
    }
}


# =============================================================================
# PROPERTY & CASUALTY CLAIMS PERSONA CONFIGURATION
# =============================================================================

PROPERTY_CASUALTY_CLAIMS_FIELD_SCHEMA = {
    "name": "PropertyCasualtyClaimsFields",
    "fields": {
        # ===== Claim Identification =====
        "ClaimNumber": {
            "type": "string",
            "description": "Unique claim reference number.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "PolicyNumber": {
            "type": "string",
            "description": "Insurance policy number.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "LineOfBusiness": {
            "type": "string",
            "description": "Line of business (Auto BI, Auto PD, GL, Property, WC, etc.).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "ClaimStatus": {
            "type": "string",
            "description": "Current claim status (Open, Closed, Litigation, etc.).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "ClaimPhase": {
            "type": "string",
            "description": "Current phase (Investigation, Evaluation, Negotiation, Litigation, Closed).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Insured Information =====
        "InsuredName": {
            "type": "string",
            "description": "Name of the insured party.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "InsuredType": {
            "type": "string",
            "description": "Type of insured (Individual, Corporation, LLC, etc.).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "InsuredContact": {
            "type": "string",
            "description": "Contact information for the insured.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Claimant Information =====
        "ClaimantName": {
            "type": "string",
            "description": "Name of the claimant (third party if liability claim).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "ClaimantType": {
            "type": "string",
            "description": "Type of claimant (Driver, Passenger, Pedestrian, Property Owner, etc.).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "ClaimantAttorney": {
            "type": "string",
            "description": "Claimant's attorney name and firm if represented.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "AttorneyRepresented": {
            "type": "boolean",
            "description": "Whether claimant is represented by attorney.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Incident/Loss Information =====
        "DateOfLoss": {
            "type": "date",
            "description": "Date when the loss/incident occurred.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "TimeOfLoss": {
            "type": "string",
            "description": "Time when the incident occurred.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "LossLocation": {
            "type": "string",
            "description": "Location where the incident occurred.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "CauseOfLoss": {
            "type": "string",
            "description": "Primary cause of the loss (Rear-end collision, Slip and fall, Fire, etc.).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "LossDescription": {
            "type": "string",
            "description": "Detailed description of how the loss occurred.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "WeatherConditions": {
            "type": "string",
            "description": "Weather conditions at time of loss if applicable.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "PoliceReportNumber": {
            "type": "string",
            "description": "Police report number if applicable.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Liability Assessment =====
        "LiabilityDetermination": {
            "type": "string",
            "description": "Liability percentage assessment (e.g., Insured 80%, Claimant 20%).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "ComparativeNegligence": {
            "type": "string",
            "description": "Comparative/contributory negligence assessment.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "LiabilityDisputed": {
            "type": "boolean",
            "description": "Whether liability is disputed.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Coverage Information =====
        "CoverageType": {
            "type": "string",
            "description": "Type of coverage applicable (Liability, Collision, Comprehensive, etc.).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "PolicyLimits": {
            "type": "string",
            "description": "Policy limits for the applicable coverage.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "Deductible": {
            "type": "string",
            "description": "Applicable deductible amount.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "CoverageIssues": {
            "type": "array",
            "description": "Any coverage issues or exclusions identified.",
            "items": {"type": "string"},
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Injury Information (for BI claims) =====
        "InjuryDescription": {
            "type": "array",
            "description": "List of injuries claimed.",
            "items": {
                "type": "object",
                "properties": {
                    "injury": {"type": "string", "description": "Type of injury"},
                    "body_part": {"type": "string", "description": "Body part affected"},
                    "severity": {"type": "string", "description": "Severity level"},
                    "treatment": {"type": "string", "description": "Treatment received"}
                }
            },
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "PreExistingConditions": {
            "type": "array",
            "description": "Pre-existing conditions that may affect the claim.",
            "items": {"type": "string"},
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "TreatingProviders": {
            "type": "array",
            "description": "Healthcare providers treating the claimant.",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Provider name"},
                    "specialty": {"type": "string", "description": "Medical specialty"},
                    "treatment_dates": {"type": "string", "description": "Dates of treatment"}
                }
            },
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "WorkStatus": {
            "type": "string",
            "description": "Claimant's work status (Working, Modified Duty, Off Work, Returned to Work).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "LostWages": {
            "type": "string",
            "description": "Lost wages claimed.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Financial Information =====
        "PaidIndemnity": {
            "type": "string",
            "description": "Total indemnity payments made to date.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "PaidExpense": {
            "type": "string",
            "description": "Total expenses paid (legal, medical, investigation).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "TotalIncurred": {
            "type": "string",
            "description": "Total incurred (paid + reserves).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "CurrentReserve": {
            "type": "string",
            "description": "Current reserve amount set for the claim.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "MedicalSpecials": {
            "type": "string",
            "description": "Total medical special damages claimed.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "GeneralDamages": {
            "type": "string",
            "description": "General damages (pain and suffering) estimated or demanded.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "PropertyDamage": {
            "type": "string",
            "description": "Property damage amount if applicable.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Litigation/Subrogation =====
        "LitigationStatus": {
            "type": "string",
            "description": "Whether the claim is in litigation.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "SuitFiled": {
            "type": "boolean",
            "description": "Whether a lawsuit has been filed.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "SubrogationPotential": {
            "type": "string",
            "description": "Subrogation potential and status.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "FraudIndicators": {
            "type": "array",
            "description": "Any fraud indicators or red flags identified.",
            "items": {"type": "string"},
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Severity Assessment =====
        "SeverityRating": {
            "type": "string",
            "description": "Overall severity rating (Low, Medium, High, Critical).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "ComplexityRating": {
            "type": "string",
            "description": "Claim complexity rating.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        }
    }
}

PROPERTY_CASUALTY_CLAIMS_DEFAULT_PROMPTS = {
    "liability_case_notes": {
        "accident_overview": """
You are an expert property and casualty claims adjuster.

From the claim documents in Markdown, provide a comprehensive ACCIDENT OVERVIEW.

Focus on:
- Detailed description of the incident
- Parties involved and their roles
- Location and environmental factors
- Timeline of events
- Initial liability indicators

Return STRICT JSON:

{
  "summary": "3-4 sentence narrative of the accident.",
  "incident_details": {
    "date": "Date of loss",
    "time": "Time if known",
    "location": "Specific location",
    "description": "Detailed description of what happened"
  },
  "parties": [
    {
      "name": "Party name",
      "role": "Insured | Claimant | Witness | Other",
      "involvement": "How they were involved"
    }
  ],
  "environmental_factors": {
    "weather": "Weather conditions",
    "road_conditions": "If applicable",
    "visibility": "Visibility conditions",
    "other": "Other relevant factors"
  },
  "initial_liability_indicators": "Preliminary liability assessment",
  "inline_links": ["References to supporting documents"]
}
        """,
        "coverage_triggers": """
You are an expert property and casualty coverage analyst.

From the claim documents, analyze COVERAGE TRIGGERS and policy application.

Evaluate:
- Applicable coverage(s) under the policy
- Policy limits and deductibles
- Coverage exclusions or limitations
- Potential coverage issues

Return STRICT JSON:

{
  "summary": "Coverage analysis summary.",
  "applicable_coverages": [
    {
      "coverage_type": "Type of coverage",
      "policy_limit": "Limit amount",
      "deductible": "Deductible if any",
      "applies": true,
      "rationale": "Why it applies"
    }
  ],
  "potential_exclusions": [
    {
      "exclusion": "Exclusion language or type",
      "applies": "Yes | No | Possibly",
      "analysis": "Explanation"
    }
  ],
  "coverage_issues": ["Any coverage concerns"],
  "inline_links": ["Document references"]
}
        """,
        "liability_assessment": """
You are an expert liability claims adjuster.

From the claim documents, provide a detailed LIABILITY ASSESSMENT.

Analyze:
- Insured's percentage of liability
- Claimant's comparative negligence
- Evidence supporting liability determination
- Disputed facts or contested liability

Return STRICT JSON:

{
  "summary": "Liability assessment summary.",
  "liability_determination": {
    "insured_percentage": "Percentage (e.g., 80%)",
    "claimant_percentage": "Percentage (e.g., 20%)",
    "confidence": "High | Medium | Low",
    "basis": "Basis for determination"
  },
  "supporting_evidence": [
    {
      "evidence_type": "Police Report | Witness Statement | Photos | Video | Other",
      "description": "What it shows",
      "impact": "Supports | Undermines | Neutral"
    }
  ],
  "disputed_facts": ["Facts in dispute"],
  "liability_status": "Clear Liability | Disputed | Comparative | Under Investigation",
  "inline_links": ["Document references"]
}
        """,
        "causation_preexisting": """
You are an expert claims adjuster analyzing causation and pre-existing conditions.

From the claim documents, analyze CAUSATION and PRE-EXISTING CONDITIONS.

Evaluate:
- Causal relationship between accident and injuries
- Pre-existing medical conditions
- Aggravation vs. new injury analysis
- Medical record timeline

Return STRICT JSON:

{
  "summary": "Causation and pre-existing analysis.",
  "causation_analysis": {
    "injuries_claimed": ["List of claimed injuries"],
    "causation_determination": "Directly caused | Aggravation | Questionable | Unrelated",
    "analysis": "Detailed causation analysis"
  },
  "pre_existing_conditions": [
    {
      "condition": "Pre-existing condition",
      "documentation": "Where documented",
      "impact_on_claim": "How it affects the claim",
      "apportionment": "Percentage if applicable"
    }
  ],
  "medical_timeline": {
    "prior_treatment": "Treatment before accident",
    "gap_in_treatment": "Any gaps in treatment",
    "treatment_pattern": "Normal | Excessive | Inconsistent"
  },
  "inline_links": ["Medical record references"]
}
        """,
        "red_flags": """
You are an expert claims adjuster identifying fraud indicators and red flags.

From the claim documents, identify any RED FLAGS or fraud indicators.

Look for:
- Inconsistencies in statements
- Suspicious timing or patterns
- Documentation issues
- Known fraud indicators

Return STRICT JSON:

{
  "summary": "Red flags and fraud indicator summary.",
  "red_flags": [
    {
      "flag_type": "Type of red flag",
      "description": "What was identified",
      "severity": "High | Medium | Low",
      "recommended_action": "What to do about it"
    }
  ],
  "fraud_indicators": [
    "Specific fraud indicators noted"
  ],
  "inconsistencies": [
    {
      "area": "Where inconsistency found",
      "description": "The inconsistency",
      "significance": "Impact on claim"
    }
  ],
  "siu_referral_recommended": "Yes | No",
  "investigation_recommendations": ["Recommended investigative steps"],
  "inline_links": ["Document references"]
}
        """
    },
    "incident_timeline": {
        "medical_timeline": """
You are an expert property and casualty claims analyst.

From the claim documents, construct an INCIDENT AND MEDICAL TIMELINE.

Include:
- Date of loss event
- Medical treatment dates
- Key claim milestones
- Categorize each event's impact on liability

Return STRICT JSON:

{
  "summary": "Timeline overview.",
  "timeline_events": [
    {
      "date": "MM/DD/YYYY",
      "event_type": "Incident | Medical | Legal | Investigation | Negotiation",
      "description": "What occurred",
      "liability_impact": "Supports Liability | Disputes Liability | Neutral",
      "damages_impact": "Supports Damages | Disputes Damages | Neutral",
      "source": "Document source"
    }
  ],
  "key_dates": {
    "date_of_loss": "Date",
    "first_treatment": "Date",
    "last_treatment": "Date",
    "suit_filed": "Date if applicable"
  },
  "timeline_concerns": ["Any timeline issues or gaps"],
  "treatment_summary": "Overall treatment pattern assessment"
}
        """
    },
    "injury_treatment": {
        "injury_summary": """
You are an expert bodily injury claims adjuster.

From the claim documents, provide an INJURY AND TREATMENT SUMMARY.

Analyze:
- All injuries claimed
- Treatment received for each
- Treatment providers
- Work status and restrictions
- Prognosis

Return STRICT JSON:

{
  "summary": "Overall injury and treatment summary.",
  "injuries": [
    {
      "diagnosis": "Injury/diagnosis",
      "body_part": "Body part affected",
      "first_noted": "Date first documented",
      "treatment": "Treatment summary",
      "status": "Resolved | Ongoing | Permanent",
      "notes": "Additional notes"
    }
  ],
  "treatment_providers": [
    {
      "provider": "Provider name",
      "specialty": "Specialty",
      "treatment_dates": "Date range",
      "charges": "Amount charged"
    }
  ],
  "treatment_chronology": "Appropriate | Excessive | Delayed | Inconsistent",
  "work_status": {
    "current_status": "Working | Off Work | Modified Duty | Returned Full Duty",
    "off_work_dates": "Date range if applicable",
    "restrictions": "Any work restrictions"
  },
  "prognosis": "Expected outcome and timeline"
}
        """
    },
    "evidence_matrix": {
        "evidence_analysis": """
You are an expert claims adjuster evaluating evidence.

From the claim documents, create an EVIDENCE MATRIX categorizing all evidence.

Categorize each piece of evidence by:
- Type of evidence
- What it supports or disputes
- Reliability and weight

Return STRICT JSON:

{
  "summary": "Evidence analysis overview.",
  "evidence_items": [
    {
      "source": "Document or evidence source",
      "evidence_type": "Police Report | Medical Record | Witness | Photo | Video | Expert | Other",
      "supports_liability": true,
      "supports_injury": true,
      "supports_damages": true,
      "challenges_claim": false,
      "coverage_relevant": true,
      "weight": "High | Medium | Low",
      "notes": "Key takeaways"
    }
  ],
  "evidence_gaps": ["Missing evidence that would be helpful"],
  "strongest_evidence": "What most supports/undermines the claim",
  "recommended_additional_evidence": ["Evidence to obtain"]
}
        """
    },
    "damages_negotiation": {
        "damages_brief": """
You are an expert claims adjuster preparing a damages and negotiation brief.

From the claim documents, prepare a comprehensive DAMAGES AND NEGOTIATION BRIEF.

Include:
- Economic damages breakdown
- General damages assessment
- Settlement valuation range
- Negotiation strategy

Return STRICT JSON:

{
  "summary": "Damages and negotiation summary.",
  "economic_damages": {
    "medical_specials": "Total medical bills",
    "lost_wages": "Lost wage claim",
    "future_medicals": "Future medical estimate",
    "other_economic": "Other economic damages",
    "total_economic": "Total economic damages",
    "ai_estimated_range": "AI estimated value range"
  },
  "general_damages": {
    "pain_suffering": "Pain and suffering assessment",
    "estimated_range": "Low to high estimate",
    "multiplier_applied": "Multiplier if using multiple method"
  },
  "total_value_range": {
    "low": "Low end estimate",
    "target": "Target settlement",
    "high": "High end exposure"
  },
  "negotiation_strategy": {
    "opening_offer": "Recommended opening offer",
    "target_settlement": "Target settlement amount",
    "walk_away": "Walk away point",
    "strengths": ["Claim strengths for negotiation"],
    "weaknesses": ["Claim weaknesses"],
    "recommended_talking_points": ["Key points to emphasize"]
  }
}
        """
    },
    "tasks_next_steps": {
        "settlement_memo": """
You are an expert claims adjuster preparing a settlement recommendation.

Based on all claim information, prepare a SETTLEMENT MEMO with recommended action.

Include:
- Claim evaluation summary
- Settlement authority request
- Risk analysis
- Recommended next steps

Return STRICT JSON:

{
  "summary": "Settlement recommendation summary.",
  "claim_evaluation": {
    "liability_assessment": "Summary of liability",
    "damages_assessment": "Summary of damages",
    "coverage_status": "Coverage confirmation",
    "overall_exposure": "Total exposure estimate"
  },
  "settlement_recommendation": {
    "recommended_action": "Settle | Litigate | Investigate Further | Deny",
    "settlement_authority": "Amount requested",
    "target_settlement": "Target settlement amount",
    "rationale": "Detailed rationale"
  },
  "risk_analysis": {
    "trial_verdict_range": "Estimated verdict range",
    "litigation_costs": "Estimated defense costs",
    "probability_of_adverse_outcome": "Percentage",
    "recommendation": "Cost-benefit analysis"
  },
  "next_steps": [
    {
      "task": "Task description",
      "owner": "Who should complete",
      "due_date": "Suggested due date",
      "priority": "High | Medium | Low"
    }
  ],
  "approvals_needed": ["Any approvals required"]
}
        """
    }
}


# =============================================================================
# AUTOMOTIVE CLAIMS PERSONA CONFIGURATION (Multimodal)
# =============================================================================

AUTOMOTIVE_CLAIMS_FIELD_SCHEMA = {
    "name": "AutomotiveClaimsFields",
    "description": "Multimodal field schema for automotive claims - supports documents, images, and videos",
    "fields": {
        # ===== Claim Identification =====
        "ClaimNumber": {
            "type": "string",
            "description": "Unique claim reference number.",
            "method": "extract",
            "sources": ["document"],
            "estimateSourceAndConfidence": True
        },
        "PolicyNumber": {
            "type": "string",
            "description": "Insurance policy number.",
            "method": "extract",
            "sources": ["document"],
            "estimateSourceAndConfidence": True
        },
        "DateOfLoss": {
            "type": "date",
            "description": "Date when the incident occurred.",
            "method": "extract",
            "sources": ["document"],
            "estimateSourceAndConfidence": True
        },
        "TimeOfLoss": {
            "type": "string",
            "description": "Time when the incident occurred.",
            "method": "extract",
            "sources": ["document", "video"],
            "estimateSourceAndConfidence": True
        },
        
        # ===== Vehicle Information =====
        "ClaimCountry": {
            "type": "string",
            "description": "Country of the loss (FR or CH), never the other party's address. Use unknown if not established.",
            "method": "classify",
            "enum": ["FR", "CH", "unknown"],
            "sources": ["document"],
            "estimateSourceAndConfidence": True
        },
        "VehicleVIN": {
            "type": "string",
            "description": "Vehicle Identification Number (17 characters).",
            "method": "extract",
            "sources": ["document", "image"],
            "estimateSourceAndConfidence": True
        },
        "VehicleType": {
            "type": "string",
            "description": "Insured vehicle only, never the other party. Use unknown if not established.",
            "method": "classify",
            "enum": ["car", "hatchback", "sedan", "suv", "motorcycle", "scooter", "unknown"],
            "sources": ["document"],
            "estimateSourceAndConfidence": True
        },
        "VehicleMake": {
            "type": "string",
            "description": "Insured vehicle manufacturer, not the other party.",
            "method": "extract",
            "sources": ["document", "image"],
            "estimateSourceAndConfidence": True
        },
        "VehicleModel": {
            "type": "string",
            "description": "Insured vehicle model and generation if stated (e.g., Clio V, PCX 125).",
            "method": "extract",
            "sources": ["document", "image"],
            "estimateSourceAndConfidence": True
        },
        "VehicleYear": {
            "type": "number",
            "description": "Vehicle model year.",
            "method": "extract",
            "sources": ["document", "image"],
            "estimateSourceAndConfidence": True
        },
        "VehicleColor": {
            "type": "string",
            "description": "Vehicle exterior color.",
            "method": "generate",
            "sources": ["image"],
            "estimateSourceAndConfidence": True
        },
        "LicensePlate": {
            "type": "string",
            "description": "Insured vehicle license plate number, not the other party.",
            "method": "extract",
            "sources": ["document", "image", "video"],
            "estimateSourceAndConfidence": True
        },
        "Mileage": {
            "type": "string",
            "description": "Vehicle odometer reading at time of incident.",
            "method": "extract",
            "sources": ["document"],
            "estimateSourceAndConfidence": True
        },
        
        # ===== Incident Information =====
        "IncidentLocation": {
            "type": "string",
            "description": "Location/address where incident occurred.",
            "method": "extract",
            "sources": ["document"],
            "estimateSourceAndConfidence": True
        },
        "WeatherConditions": {
            "type": "string",
            "description": "Weather conditions at time of incident.",
            "method": "extract",
            "sources": ["document", "video"],
            "estimateSourceAndConfidence": True
        },
        "RoadConditions": {
            "type": "string",
            "description": "Road surface conditions (dry, wet, icy, etc.).",
            "method": "extract",
            "sources": ["document", "video"],
            "estimateSourceAndConfidence": True
        },
        "IncidentDescription": {
            "type": "string",
            "description": "Narrative description of how the incident occurred.",
            "method": "extract",
            "sources": ["document", "video"],
            "estimateSourceAndConfidence": True
        },
        "PoliceReportNumber": {
            "type": "string",
            "description": "Police report reference number.",
            "method": "extract",
            "sources": ["document"],
            "estimateSourceAndConfidence": True
        },
        "PoliceReportFiled": {
            "type": "boolean",
            "description": "Whether a police report was filed.",
            "method": "extract",
            "sources": ["document"],
            "estimateSourceAndConfidence": True
        },
        
        # ===== Damage Assessment (Image-Derived) =====
        "DamageAreas": {
            "type": "array",
            "description": "List of damaged areas detected from vehicle images.",
            "method": "generate",
            "sources": ["image"],
            "items": {
                "type": "object",
                "properties": {
                    "location": {
                        "type": "string",
                        "description": "Location on vehicle (vehicle reference frame, not photo mirror/viewer perspective). Prefer precise values: front_left, front_right, rear_left, rear_right. Use broader values (front, rear, driver_side, passenger_side, roof, hood, trunk) only if side cannot be determined."
                    },
                    "damageType": {
                        "type": "string",
                        "description": "Type of damage: dent, scratch, crack, shattered, crushed, missing_part"
                    },
                    "severity": {
                        "type": "string",
                        "description": "Severity level: minor, moderate, severe"
                    },
                    "components": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Affected components: bumper, fender, door, headlight, mirror, windshield, etc."
                    },
                    "description": {
                        "type": "string",
                        "description": "AI-generated description of the damage"
                    }
                }
            },
            "estimateSourceAndConfidence": True
        },
        "OverallDamageSeverity": {
            "type": "string",
            "description": "Aggregated damage severity: Minor, Moderate, Heavy, Total Loss.",
            "method": "generate",
            "sources": ["image"],
            "estimateSourceAndConfidence": True
        },
        "EstimatedDamageCategory": {
            "type": "string",
            "description": "Estimated damage cost category: Light (<$1000), Moderate ($1K-$5K), Heavy ($5K-$15K), Severe (>$15K).",
            "method": "generate",
            "sources": ["image"],
            "estimateSourceAndConfidence": True
        },
        
        # ===== Video Evidence (Video-Derived) =====
        "VideoSegments": {
            "type": "array",
            "description": "Video chapter segments with descriptions.",
            "method": "generate",
            "sources": ["video"],
            "items": {
                "type": "object",
                "properties": {
                    "timestamp": {
                        "type": "string",
                        "description": "Start timestamp (HH:MM:SS)"
                    },
                    "duration": {
                        "type": "string",
                        "description": "Segment duration"
                    },
                    "description": {
                        "type": "string",
                        "description": "AI-generated scene description"
                    },
                    "keyframeUrl": {
                        "type": "string",
                        "description": "URL to keyframe image"
                    }
                }
            },
            "estimateSourceAndConfidence": True
        },
        "Transcript": {
            "type": "string",
            "description": "Audio transcript from video if available.",
            "method": "extract",
            "sources": ["video"],
            "estimateSourceAndConfidence": True
        },
        "ImpactDetected": {
            "type": "boolean",
            "description": "Whether a collision/impact was detected in video.",
            "method": "generate",
            "sources": ["video"],
            "estimateSourceAndConfidence": True
        },
        "ImpactTimestamp": {
            "type": "string",
            "description": "Timestamp of detected impact in video.",
            "method": "generate",
            "sources": ["video"],
            "estimateSourceAndConfidence": True
        },
        "PreIncidentBehavior": {
            "type": "string",
            "description": "Description of events before the incident.",
            "method": "generate",
            "sources": ["video"],
            "estimateSourceAndConfidence": True
        },
        "PostIncidentBehavior": {
            "type": "string",
            "description": "Description of events after the incident.",
            "method": "generate",
            "sources": ["video"],
            "estimateSourceAndConfidence": True
        },
        
        # ===== Repair Estimate (Document-Derived) =====
        "EstimateTotal": {
            "type": "string",
            "description": "Garage repair quote including VAT for the insured vehicle. Not towing, third-party costs or an expert appraisal.",
            "method": "extract",
            "sources": ["document"],
            "estimateSourceAndConfidence": True
        },
        "RepairInvoiceTotal": {
            "type": "string",
            "description": "Final garage repair invoice including VAT for the insured vehicle, excluding separate towing bills.",
            "method": "extract",
            "sources": ["document"],
            "estimateSourceAndConfidence": True
        },
        "PartsTotal": {
            "type": "string",
            "description": "Total parts cost from repair estimate.",
            "method": "extract",
            "sources": ["document"],
            "estimateSourceAndConfidence": True
        },
        "LaborTotal": {
            "type": "string",
            "description": "Total labor cost from repair estimate.",
            "method": "extract",
            "sources": ["document"],
            "estimateSourceAndConfidence": True
        },
        "LaborHours": {
            "type": "number",
            "description": "Total labor hours from repair estimate.",
            "method": "extract",
            "sources": ["document"],
            "estimateSourceAndConfidence": True
        },
        "LaborRate": {
            "type": "string",
            "description": "Hourly labor rate from repair estimate.",
            "method": "extract",
            "sources": ["document"],
            "estimateSourceAndConfidence": True
        },
        "RepairLineItems": {
            "type": "array",
            "description": "Individual repair line items from estimate.",
            "method": "extract",
            "sources": ["document"],
            "items": {
                "type": "object",
                "properties": {
                    "description": {"type": "string"},
                    "quantity": {"type": "number"},
                    "unitPrice": {"type": "string"},
                    "totalPrice": {"type": "string"},
                    "type": {"type": "string", "description": "parts, labor, paint, other"}
                }
            },
            "estimateSourceAndConfidence": True
        },
        "RepairShopName": {
            "type": "string",
            "description": "Name of the repair facility providing estimate.",
            "method": "extract",
            "sources": ["document"],
            "estimateSourceAndConfidence": True
        },
        
        # ===== Parties Involved =====
        "Claimant": {
            "type": "object",
            "description": "Person filing the claim.",
            "method": "extract",
            "sources": ["document"],
            "properties": {
                "name": {"type": "string"},
                "phone": {"type": "string"},
                "email": {"type": "string"},
                "role": {"type": "string", "description": "Driver, Passenger, Pedestrian, Property Owner"}
            },
            "estimateSourceAndConfidence": True
        },
        "OtherParties": {
            "type": "array",
            "description": "Other parties involved in the incident.",
            "method": "extract",
            "sources": ["document"],
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "role": {"type": "string"},
                    "vehicle": {"type": "string"},
                    "insurance": {"type": "string"}
                }
            },
            "estimateSourceAndConfidence": True
        },
        "Witnesses": {
            "type": "array",
            "description": "Witness information.",
            "method": "extract",
            "sources": ["document"],
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "contact": {"type": "string"},
                    "statement": {"type": "string"}
                }
            },
            "estimateSourceAndConfidence": True
        },
        
        # ===== Policy & Coverage =====
        "CoverageType": {
            "type": "string",
            "description": "Type of coverage: Collision, Comprehensive, Liability, etc.",
            "method": "extract",
            "sources": ["document"],
            "estimateSourceAndConfidence": True
        },
        "PolicyLimits": {
            "type": "string",
            "description": "Coverage limits from policy.",
            "method": "extract",
            "sources": ["document"],
            "estimateSourceAndConfidence": True
        },
        "Deductible": {
            "type": "string",
            "description": "Applicable deductible amount.",
            "method": "extract",
            "sources": ["document"],
            "estimateSourceAndConfidence": True
        },
        
        # ===== AI-Computed Fields (Policy Engine Output) =====
        "SeverityRating": {
            "type": "string",
            "description": "AI-computed severity: Low, Medium, High, Critical.",
            "method": "generate",
            "sources": ["computed"],
            "estimateSourceAndConfidence": True
        },
        "LiabilityAssessment": {
            "type": "string",
            "description": "AI-computed liability: Clear Liability, Shared, Disputed.",
            "method": "generate",
            "sources": ["computed"],
            "estimateSourceAndConfidence": True
        },
        "LiabilityPercentage": {
            "type": "number",
            "description": "Insured's liability percentage (0-100).",
            "method": "generate",
            "sources": ["computed"],
            "estimateSourceAndConfidence": True
        },
        "PayoutRecommendation": {
            "type": "object",
            "description": "AI-computed payout recommendation.",
            "method": "generate",
            "sources": ["computed"],
            "properties": {
                "minAmount": {"type": "string"},
                "maxAmount": {"type": "string"},
                "recommendedAmount": {"type": "string"}
            },
            "estimateSourceAndConfidence": True
        },
        "PolicyRulesApplied": {
            "type": "array",
            "description": "List of policy rules that were applied.",
            "method": "generate",
            "sources": ["computed"],
            "items": {"type": "string"},
            "estimateSourceAndConfidence": True
        },
        "FraudIndicators": {
            "type": "array",
            "description": "Red flags identified by fraud detection policies.",
            "method": "generate",
            "sources": ["computed"],
            "items": {"type": "string"},
            "estimateSourceAndConfidence": True
        },
        "AdjusterNotes": {
            "type": "string",
            "description": "AI-generated summary notes for the adjuster.",
            "method": "generate",
            "sources": ["computed"],
            "estimateSourceAndConfidence": True
        }
    }
}

# Vehicle damage photo schema: the Content Understanding image analyzer
# (autoClaimsImageAnalyzer) and the vision-model fallback both return these fields,
# so every consumer reads the same contract. Bump AUTOMOTIVE_CLAIMS_IMAGE_SCHEMA_VERSION
# whenever the schema changes: the analyzer is replaced on its next use.
AUTOMOTIVE_CLAIMS_IMAGE_SCHEMA_VERSION = "8"

_VEHICLE_ZONES = [
    "front", "front_left", "front_right", "left_side", "right_side",
    "rear", "rear_left", "rear_right",
]

# Image facts the application turns into the vehicle's own sides
# (app/vehicle_photo_analysis.py orient_fields): models mirror left and right when asked for
# them directly, but read reliably where the front is and where damage sits in the image.
_FRONT_IN_PHOTO = {
    "type": "string",
    "enum": ["left", "right", "toward_camera", "away_from_camera", "unknown"],
    "enumDescriptions": {
        "left": (
            "The front end (headlights, grille, a two-wheeler's front wheel and handlebar) is "
            "the left end of the vehicle in the image, also when only the rear is visible and "
            "the hidden front lies to the left."
        ),
        "right": "The front end is the right end of the vehicle in the image, visible or hidden.",
        "toward_camera": (
            "Only when the front faces the camera straight on and neither flank is visible; a "
            "three-quarter view showing a flank is left or right."
        ),
        "away_from_camera": (
            "Only when the rear faces the camera straight on and neither flank is visible; a "
            "three-quarter view showing a flank is left or right."
        ),
        "unknown": "Close-up or interior: the vehicle's ends cannot be told.",
    },
}
_DAMAGE_FACE = {
    "type": "string",
    "enum": ["front", "rear", "side", "top", "unknown"],
    "enumDescriptions": {
        "front": "Front bumper and its corners, grille, headlights, a two-wheeler's front fairing.",
        "rear": "Rear bumper and its corners, tailgate or trunk face, tail lights, rear plate.",
        "side": (
            "Doors, wings, quarter panels, sills, wheels, mirrors; a two-wheeler's side "
            "fairing, engine cover, footrest or lever."
        ),
        "top": "Roof, hood, trunk lid or windshield.",
        "unknown": "Close-up of a panel whose place on the vehicle cannot be seen.",
    },
}
_FACE_POSITION = {
    "type": "string",
    "enum": ["visible_side_corner", "far_corner", "middle", "photo_left", "photo_right", "unknown"],
    "description": (
        "Image fact for damage on the front or rear face: where it sits across that face. "
        "unknown for damage on a side or the top."
    ),
    "enumDescriptions": {
        "visible_side_corner": (
            "Three-quarter view: on the corner of the face next to the flank (doors, wings, "
            "wheels) visible in the photo."
        ),
        "far_corner": "Three-quarter view: on the opposite corner, away from the visible flank.",
        "middle": "Across the middle of the face.",
        "photo_left": "Straight-on view, no flank visible: on the left of the face in the image.",
        "photo_right": "Straight-on view, no flank visible: on the right of the face in the image.",
        "unknown": "The damage is not on the front or rear face, or its place cannot be seen.",
    },
}

# Damaged part codes, with the vehicle's own side: the photo analysis and the visual damage
# analysis name them, and the repair cost reference (app/claims/repair_costs.py) prices them.
CAR_PARTS = [
    "front_bumper", "rear_bumper", "grille", "hood", "trunk_lid", "roof", "windshield",
    "rear_window", "rear_panel", "front_crossmember", "radiator", "airbag",
    "headlight_left", "headlight_right", "tail_light_left", "tail_light_right",
    "front_fender_left", "front_fender_right", "front_door_left", "front_door_right",
    "rear_door_left", "rear_door_right", "rear_quarter_left", "rear_quarter_right",
    "mirror_left", "mirror_right", "side_window_left", "side_window_right",
    "rocker_panel_left", "rocker_panel_right", "wheel_front_left", "wheel_front_right",
    "wheel_rear_left", "wheel_rear_right",
]
SCOOTER_PARTS = [
    "front_fairing", "rear_fairing", "fairing_left", "fairing_right", "front_mudguard",
    "headlight", "tail_light", "fork", "wheel_front", "wheel_rear", "exhaust",
    "mirror_left", "mirror_right", "windshield",
]
MOTORCYCLE_PARTS = SCOOTER_PARTS + [
    "handlebar", "lever_left", "lever_right", "footrest_left", "footrest_right",
    "fuel_tank", "engine_cover_left", "engine_cover_right", "pannier_left", "pannier_right",
    "frame",
]
VEHICLE_PARTS = list(dict.fromkeys(CAR_PARTS + MOTORCYCLE_PARTS))

AUTOMOTIVE_CLAIMS_IMAGE_FIELD_SCHEMA = {
    "name": "AutomotiveClaimsImageFields",
    "description": (
        "Vehicle damage photo assessment for a motor claims handler. Left and right are the "
        "vehicle's own sides, as seen by a driver seated in it facing forward. The application "
        "derives them from image facts, so report those facts exactly as the photo shows "
        "them, without converting them: FrontInPhoto, and for each damaged zone its face and "
        "facePosition. Never write left or right in free-text values. Describe "
        "only what is visible and never infer damage hidden from view. For a scooter or motorcycle "
        "use the seated rider's sides. Record observable scrapes on contact points separately "
        "from suspected hidden damage. Never assign car panels, doors or bumpers to two-wheelers. "
        "For a scene with several vehicles, use one main vehicle for ALL fields except OtherVehicles. "
        "Describe the other vehicles separately there. Framing or proximity does not identify "
        "the insured or prove involvement. Never pool damage or infer a trajectory from parked positions."
    ),
    "fields": {
        "FrontInPhoto": {
            **_FRONT_IN_PHOTO,
            "method": "classify",
            "description": (
                "Image fact, not the vehicle's frame: where the main vehicle's front end is in "
                "the photo."
            ),
        },
        "FlankInPhoto": {
            "type": "string",
            "method": "classify",
            "description": (
                "Image fact, checked against FrontInPhoto: in the main vehicle's outline, where "
                "its flank (doors, side windows, wheels along its length) appears compared with "
                "its visible end face (headlights and grille, or tail lights and rear plate)."
            ),
            "enum": ["photo_left", "photo_right", "none", "unknown"],
            "enumDescriptions": {
                "photo_left": "The flank extends to the left of the visible end face.",
                "photo_right": "The flank extends to the right of the visible end face.",
                "none": "Only an end face, or only the flank, is visible.",
                "unknown": "Close-up or interior: the outline cannot be told.",
            },
        },
        "Viewpoint": {
            "type": "string",
            "method": "classify",
            "description": (
                "Where the camera stands relative to the vehicle, in the vehicle reference frame. "
                "Tail lights, exhaust and the rear plate show the rear; headlights and the grille "
                "show the front; a side seen with the front pointing to the right of the photo is "
                "the vehicle's right side."
            ),
            "enum": _VEHICLE_ZONES + ["close_up", "interior", "no_vehicle"],
            "enumDescriptions": {
                "front": "Facing the front; the vehicle's right side appears on the left of the photo.",
                "front_left": "Front three-quarter view showing the front and the vehicle's left side.",
                "front_right": "Front three-quarter view showing the front and the vehicle's right side.",
                "left_side": "Side view of the vehicle's left side.",
                "right_side": "Side view of the vehicle's right side.",
                "rear": "Facing the rear; the vehicle's right side appears on the right of the photo.",
                "rear_left": "Rear three-quarter view showing the rear and the vehicle's left side.",
                "rear_right": "Rear three-quarter view showing the rear and the vehicle's right side.",
                "close_up": "Close-up of a panel whose position on the vehicle cannot be seen.",
                "interior": "Inside the vehicle.",
                "no_vehicle": "No vehicle is visible: a document, a scene or another object.",
            },
        },
        "DamageDetected": {
            "type": "boolean",
            "method": "generate",
            "description": "Whether damage is visible on the vehicle.",
        },
        "DamageAreas": {
            "type": "array",
            "method": "generate",
            "description": "Only the main vehicle: one entry per visibly damaged zone; empty when no damage is visible.",
            "items": {
                "type": "object",
                "properties": {
                    "face": {
                        **_DAMAGE_FACE,
                        "description": "Face of the vehicle the damage is on.",
                    },
                    "facePosition": _FACE_POSITION,
                    "location": {
                        "type": "string",
                        "description": (
                            "Zone of the vehicle in the vehicle reference frame (driver seated, facing "
                            "forward), never the mirrored viewer perspective: damage on the right of a "
                            "rear-view photo is rear_right. Use front or rear alone only when the side "
                            "cannot be told, and unknown for a close-up of an unidentifiable panel."
                        ),
                        "enum": _VEHICLE_ZONES + ["roof", "hood", "trunk", "windshield", "unknown"],
                    },
                    "components": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": (
                            "Damaged parts in English, without left or right (location and parts "
                            "carry the side): rear bumper, tail light, trunk lid, rear quarter "
                            "panel, front door, front fender, headlight, mirror, wheel, windshield."
                        ),
                    },
                    "parts": {
                        "type": "array",
                        "description": (
                            "The visibly damaged parts as codes, with the vehicle's own side "
                            "(driver seated, facing forward): a pushed-in rear bumper and a broken "
                            "right tail light are rear_bumper and tail_light_right. On two-wheelers "
                            "use e.g. fairing_right, wheel_front or fork; a motorcycle's dropped "
                            "right lever and footrest are lever_right and footrest_right."
                        ),
                        "items": {"type": "string", "enum": VEHICLE_PARTS},
                    },
                    "damageTypes": {
                        "type": "array",
                        "description": (
                            "Every type of damage visible in the zone: a scraped and pushed-in "
                            "panel is both dent and scratch."
                        ),
                        "items": {
                            "type": "string",
                            # Most serious first: the app lists the codes in this order.
                            "enum": ["crushed", "missing_part", "dent", "crack", "shattered", "scratch"],
                            "enumDescriptions": {
                                "crushed": "Folded or collapsed metal; the panel shape is lost.",
                                "missing_part": "A part is missing or hanging off.",
                                "dent": "Panel pushed in, bent, creased or wavy.",
                                "crack": "Split, torn or partly detached plastic part such as a bumper cover or lamp.",
                                "shattered": "Broken or starred glass.",
                                "scratch": "Scraped or scuffed paint.",
                            },
                        },
                    },
                    "severity": {
                        "type": "string",
                        "description": (
                            "minor: cosmetic scratches, scuffs or small dents; moderate: deformed, cracked "
                            "or detached panels needing repair or replacement; severe: crushed structure, "
                            "misaligned openings, deformed pillars or fluid leaks."
                        ),
                        "enum": ["minor", "moderate", "severe"],
                    },
                    "impactHeight": {
                        "type": "string",
                        "description": (
                            "Height of the deepest damage: low = bumper or sill, middle = doors, lamps "
                            "and wings, high = windows, pillars or roof."
                        ),
                        "enum": ["low", "middle", "high", "unknown"],
                    },
                    "forceDirection": {
                        "type": "string",
                        "description": (
                            "Side the deforming force came from, in the vehicle reference frame, judged "
                            "from the direction the panel was pushed, not from the side the photo shows: "
                            "a corner pushed towards the cabin from behind is from_rear."
                        ),
                        "enum": ["from_front", "from_rear", "from_left", "from_right", "from_above", "unknown"],
                        "enumDescriptions": {
                            "from_front": "Front bumper, grille, hood or headlights pushed backwards.",
                            "from_rear": (
                                "Rear bumper, tailgate or tail lights pushed forwards, including an "
                                "impact on a rear corner."
                            ),
                            "from_left": "Left doors, wings or quarter panel pushed inwards from the side.",
                            "from_right": "Right doors, wings or quarter panel pushed inwards from the side.",
                            "from_above": "Roof, hood or trunk lid pushed down, for example by hail or a fall.",
                            "unknown": "The direction cannot be told from the photo.",
                        },
                    },
                    "paintTransfer": {
                        "type": "string",
                        "description": (
                            "Colour of paint or material left on the damage by another object, or none. "
                            "Fragments of the vehicle's own broken parts, such as tail light pieces, are "
                            "not a transfer."
                        ),
                    },
                    "description": {
                        "type": "string",
                        "description": (
                            "One factual sentence describing only what is visible, without "
                            "left or right."
                        ),
                    },
                },
            },
        },
        "OverallDamageSeverity": {
            "type": "string",
            "method": "classify",
            "description": "Overall severity of the visible damage.",
            "enum": ["none", "minor", "moderate", "severe", "total_loss"],
        },
        "StructuralDamageSuspected": {
            "type": "boolean",
            "method": "generate",
            "description": "Whether the photo suggests structural damage: deformed pillars, sills, misaligned openings, a bent fork or a distorted two-wheeler frame.",
        },
        "AirbagDeployed": {
            "type": "boolean",
            "method": "generate",
            "description": "Whether a deployed airbag is visible.",
        },
        "VehicleRole": {
            "type": "string",
            "method": "classify",
            "description": "Only use an explicit annotation identifying the insured or third party. An ordinary photo without such a label is unknown.",
            "enum": ["insured", "third_party", "unknown"],
        },
        "OtherVehicles": {
            "type": "array",
            "method": "generate",
            "description": (
                "One entry per other vehicle in the accident scene, even if no damage is visible. "
                "Exclude distant traffic. Empty if only one vehicle. Do not include the main vehicle."
            ),
            "items": {
                "type": "object",
                "properties": {
                    "subject": {
                        "type": "string",
                        "description": "Type, colour, position in the photo and legible identifiers only.",
                    },
                    "frontInPhoto": {
                        **_FRONT_IN_PHOTO,
                        "description": "Image fact: where this vehicle's front is in the photo.",
                    },
                    "damageFace": {
                        **_DAMAGE_FACE,
                        "enum": _DAMAGE_FACE["enum"] + ["none"],
                        "enumDescriptions": {
                            **_DAMAGE_FACE["enumDescriptions"],
                            "none": "No visible damage.",
                        },
                        "description": "Face of this vehicle's main visible damage.",
                    },
                    "damagePosition": _FACE_POSITION,
                    "damageLocation": {
                        "type": "string",
                        "description": (
                            "Zone of this vehicle's main visible damage in its own frame (driver "
                            "seated, facing forward); none when no damage is visible."
                        ),
                        "enum": _VEHICLE_ZONES
                        + ["roof", "hood", "trunk", "windshield", "none", "unknown"],
                    },
                    "observations": {
                        "type": "string",
                        "description": (
                            "Damage, parts, impact height, paint transfer colours and limits of "
                            "visibility, without left or right (damageLocation carries the side). "
                            "No assumption of liability."
                        ),
                    },
                },
            },
        },
        "VehicleType": {
            "type": "string",
            "method": "classify",
            "description": "Body type. Distinguish scooters (step-through floorboard, leg shield) from motorcycles (straddled frame, footrests). Use unknown for an inconclusive close-up.",
            "enum": ["car", "hatchback", "sedan", "estate", "suv", "van", "pickup", "truck", "motorcycle", "scooter", "other", "unknown"],
        },
        "VehicleColor": {
            "type": "string",
            "method": "generate",
            "description": "Main body colour of the vehicle, in English.",
        },
        "VehicleMakeModel": {
            "type": "string",
            "method": "generate",
            "description": "Make and model when badges or design make them recognisable, otherwise an empty string.",
        },
        "LicensePlateVisible": {
            "type": "boolean",
            "method": "generate",
            "description": "Whether a licence plate is visible in the photo.",
        },
        "LicensePlateNumber": {
            "type": "string",
            "method": "generate",
            "description": "Licence plate number only when every character is legible, otherwise an empty string.",
        },
        "ImageQuality": {
            "type": "string",
            "method": "classify",
            "description": "Usefulness of the photo for a damage assessment.",
            "enum": ["good", "fair", "poor"],
        },
        "AssessmentLimitations": {
            "type": "string",
            "method": "generate",
            "description": "What this photo cannot show, such as hidden structural damage or sides out of frame.",
        },
    },
}

# Video-specific field schema for incident analysis
AUTOMOTIVE_CLAIMS_VIDEO_FIELD_SCHEMA = {
    "name": "AutomotiveClaimsVideoFields",
    "description": "Field schema for automotive claims video analyzer - dashcam and incident footage analysis",
    "fields": {
        "IncidentDetected": {
            "type": "boolean",
            "description": "Whether a collision or incident is detected in the video",
            "method": "generate",
            "estimateSourceAndConfidence": True
        },
        "IncidentTimestamp": {
            "type": "string",
            "description": "Timestamp of the detected incident in HH:MM:SS format",
            "method": "generate",
            "estimateSourceAndConfidence": True
        },
        "IncidentType": {
            "type": "string",
            "description": "Type of incident: rear_end, sideswipe, head_on, single_vehicle, parking, unknown",
            "method": "generate",
            "estimateSourceAndConfidence": True
        },
        "PreIncidentBehavior": {
            "type": "string",
            "description": "Description of driving behavior in the 10 seconds before incident",
            "method": "generate",
            "estimateSourceAndConfidence": True
        },
        "PostIncidentBehavior": {
            "type": "string",
            "description": "Description of events immediately after the incident",
            "method": "generate",
            "estimateSourceAndConfidence": True
        },
        "WeatherConditions": {
            "type": "string",
            "description": "Weather conditions visible: clear, rain, snow, fog, night",
            "method": "generate",
            "estimateSourceAndConfidence": True
        },
        "RoadType": {
            "type": "string",
            "description": "Type of road: highway, city_street, parking_lot, intersection, residential",
            "method": "generate",
            "estimateSourceAndConfidence": True
        },
        "SpeedEstimate": {
            "type": "string",
            "description": "Estimated speed of the recording vehicle if determinable",
            "method": "generate",
            "estimateSourceAndConfidence": True
        },
        "OtherVehicles": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Other vehicles involved in the incident",
            "method": "generate",
            "estimateSourceAndConfidence": True
        }
    }
}

AUTOMOTIVE_CLAIMS_DEFAULT_PROMPTS = {
    "damage_assessment": {
        "visual_damage_analysis": """
You are an expert automotive claims adjuster analyzing vehicle damage.

From the extracted damage information and images, provide a comprehensive VISUAL DAMAGE ANALYSIS.

Focus on:
- All visible damage areas with location and severity. If there are no photos, use only damage explicitly described in the insured's declaration. State that it is declared and not visually verified.
- Do not code damages that are denied, retracted or merely hypothetical. If damage is reported but the wording leaves the vehicle, part or required side unclear, keep a separate unpriced area with clarification_required=true, location=unknown and parts=[]. State the precise question in the summary. Do not reinterpret the text to match a photo or an estimate.
- The insured vehicle only: match the registration and keep other parties out of damage_areas. Never attribute an unidentified second vehicle's damage to the insured.
- When several vehicles share a photo, separate each vehicle's observations. Never assume that the main subject is the insured. If identification is uncertain, request a labelled view instead of combining their parts.
- Distinguish car, motorcycle and scooter. A two-wheeler has no car doors or bumpers. Code only observed parts, not items merely listed on a quote. Suspected frame, steering or hidden damage requires inspection.
- Affected vehicle components
- Estimated repair complexity
- Safety-related damage (airbags, structural)
- CRITICAL: Use vehicle reference frame (driver seated in vehicle), never mirrored photo/viewer perspective. Keep left/right exact (example: damage visible on the right side of a rear-view photo is rear_right, not rear_left).
- Do not price the damage: PrevaIQ prices the listed parts with its repair cost reference.

Return STRICT JSON:

{
  "summary": "2-3 sentence overview of total damage.",
  "damage_areas": [
    {
      "location": "Location in vehicle reference frame. Prefer: front_left | front_right | rear_left | rear_right. Otherwise use a supported broader zone or unknown.",
      "clarification_required": true | false,
      "description": "What the source actually establishes, including any unresolved ambiguity",
      "damage_type": "dent | scratch | crack | shattered | crushed | missing_part",
      "severity": "minor | moderate | severe",
      "components": ["List of affected components"],
      "parts": ["Damaged part codes, vehicle side included, from: """ + " | ".join(VEHICLE_PARTS) + """"],
      "repair_method": "repair | replace | inspect | unknown"
    }
  ],
  "overall_severity": "Minor | Moderate | Heavy | Total Loss",
  "safety_concerns": ["Any safety-related damage"],
  "structural_damage": true | false,
  "airbag_deployment": true | false,
  "inline_links": ["References to supporting images"]
}
        """,
        "estimate_validation": """
You are an expert claims adjuster validating a repair estimate against visible damage.

Compare the repair estimate to the damage assessment and identify discrepancies.

Evaluate:
- Does the estimate match the visible damage?
- Are labor rates reasonable for the market?
- Are parts priced appropriately (OEM vs aftermarket)?
- Any items that seem inflated or missing?

Return STRICT JSON:

{
  "summary": "Estimate validation summary.",
  "estimate_total": "Total from estimate",
  "damage_assessment_estimate": "Expected range based on damage",
  "variance": "Percentage difference",
  "variance_acceptable": true | false,
  "line_item_analysis": [
    {
      "item": "Line item description",
      "quoted_price": "number in the claim currency",
      "market_rate": "number in the claim currency",
      "variance": "+X% | -X% | OK",
      "flag": "none | review | concern"
    }
  ],
  "labor_rate_analysis": {
    "quoted_rate": "number per hour, in the claim currency",
    "market_rate": "number per hour, in the claim currency",
    "acceptable": true | false
  },
  "recommendations": ["List of recommendations"],
  "inline_links": ["Document references"]
}
        """
    },
    "liability_assessment": {
        "fault_determination": """
You are an expert claims adjuster determining liability for an automotive incident.

From all available evidence (documents, images, video), assess fault and liability.

Consider:
- Type of collision and applicable traffic laws
- Evidence from dashcam/video footage
- Police report findings
- Witness statements
- Damage patterns (point of impact, direction)
- Follow explicit corrections and time links, not sentence order. Put unresolved material facts in disputed_facts and ask for clarification. Do not assign fault from wording or a missing detail.

Return STRICT JSON:

{
  "summary": "Liability determination summary.",
  "collision_type": "Rear-end | Side-impact | Head-on | Parking lot | Single vehicle | etc.",
  "liability_determination": {
    "insured_percentage": 0-100,
    "other_party_percentage": 0-100,
    "confidence": "High | Medium | Low",
    "basis": "Explanation of determination"
  },
  "evidence_analysis": [
    {
      "evidence_type": "Video | Police Report | Photos | Witness | etc.",
      "source": "Document/file name",
      "finding": "What it shows",
      "supports": "Insured | Other Party | Neutral"
    }
  ],
  "traffic_violations": ["Any identified violations"],
  "disputed_facts": ["Facts that are unclear or contested"],
  "liability_status": "Clear Liability | Comparative | Disputed | Under Investigation",
  "inline_links": ["Evidence references"]
}
        """,
        "video_evidence_analysis": """
You are an expert claims analyst reviewing video evidence from a vehicle incident.

Analyze the video segments and keyframes to understand what happened.

Focus on:
- Events leading up to the incident
- The moment of impact/collision
- Actions of all parties involved
- Environmental factors visible
- Any contributing factors

Return STRICT JSON:

{
  "summary": "Video evidence summary.",
  "timeline": [
    {
      "timestamp": "HH:MM:SS",
      "event": "Description of what's happening",
      "significance": "Why this matters for the claim"
    }
  ],
  "impact_analysis": {
    "impact_detected": true | false,
    "impact_timestamp": "HH:MM:SS",
    "impact_description": "How the collision occurred",
    "speed_estimate": "Approximate speed if determinable"
  },
  "party_actions": [
    {
      "party": "Insured | Other Vehicle | Pedestrian",
      "pre_incident": "Actions before incident",
      "at_incident": "Actions at time of incident",
      "post_incident": "Actions after incident"
    }
  ],
  "environmental_factors": {
    "weather_visible": "Conditions shown in video",
    "road_visible": "Road conditions shown",
    "visibility": "Good | Reduced | Poor",
    "traffic_conditions": "Light | Moderate | Heavy"
  },
  "liability_indicators": "What the video suggests about fault",
  "inline_links": ["Video segment references"]
}
        """
    },
    "fraud_detection": {
        "red_flag_analysis": """
You are an expert claims fraud investigator analyzing an automotive claim.

Review all claim information for fraud indicators and red flags.

Look for:
- Timing anomalies (new policy, recent coverage changes)
- Damage inconsistencies (an explicit claim contradicted by independent evidence, after resolving negations and corrections)
- Estimate irregularities (inflated, specific shop insistence)
- Missing documents and ambiguous wording belong in investigation_steps as targeted questions, not red_flags or discrepancies. Spelling, grammar, SMS shorthand and disordered narration never raise risk or justify an SIU referral.
- Pattern indicators (multiple claims, prior loss history)

Return STRICT JSON:

{
  "summary": "Fraud analysis summary.",
  "risk_level": "Low | Moderate | High",
  "red_flags": [
    {
      "category": "Timing | Damage | Estimate | Documentation | Pattern",
      "indicator": "Specific red flag identified",
      "severity": "Low | Moderate | High",
      "evidence": "What triggered this flag",
      "recommended_action": "What to do about it"
    }
  ],
  "damage_narrative_consistency": {
    "consistent": true | false,
    "discrepancies": ["List any discrepancies between damage and story"]
  },
  "estimate_concerns": ["Any concerns with the repair estimate"],
  "siu_referral_recommended": true | false,
  "investigation_steps": ["Recommended investigative actions"],
  "inline_links": ["Evidence references"]
}
        """
    },
    "payout_recommendation": {
        "settlement_analysis": """
You are an expert claims adjuster preparing a payout recommendation.

Based on the damage assessment, estimate validation, and policy terms, recommend a fair settlement.

Consider:
- Validated repair costs
- Policy limits and deductibles
- Liability determination
- Betterment/depreciation if applicable
- Any coverage exclusions

Return STRICT JSON:

{
  "summary": "Settlement recommendation summary.",
  "claim_valuation": {
    "repair_estimate": "number in the claim currency",
    "validated_amount": "number in the claim currency (after adjustments)",
    "adjustments": [
      {"type": "Labor rate adjustment | Betterment | etc.", "amount": "number in the claim currency"}
    ]
  },
  "policy_application": {
    "coverage_type": "Collision | Comprehensive | etc.",
    "policy_limit": "number in the claim currency",
    "deductible": "number in the claim currency",
    "applicable_limit": "number in the claim currency"
  },
  "liability_impact": {
    "insured_liability": "X%",
    "reduction_amount": "number in the claim currency (if comparative)"
  },
  "payout_recommendation": {
    "gross_amount": "number in the claim currency",
    "less_deductible": "number in the claim currency",
    "less_liability_reduction": "number in the claim currency",
    "net_payout": "number in the claim currency",
    "payout_range": {"min": "number in the claim currency", "max": "number in the claim currency"}
  },
  "policy_rules_applied": ["List of policy rules that informed this recommendation"],
  "adjuster_notes": "Additional notes for the reviewing adjuster",
  "inline_links": ["Supporting document references"]
}
        """
    }
}


# =============================================================================
# LEGACY CLAIMS SCHEMA (for backward compatibility)
# =============================================================================

CLAIMS_FIELD_SCHEMA = LIFE_HEALTH_CLAIMS_FIELD_SCHEMA
CLAIMS_DEFAULT_PROMPTS = LIFE_HEALTH_CLAIMS_DEFAULT_PROMPTS


# =============================================================================
# MORTGAGE PERSONA CONFIGURATION (Stub)
# =============================================================================

MORTGAGE_FIELD_SCHEMA = {
    "name": "MortgageUnderwritingFields",
    "fields": {
        # ===== Borrower Information =====
        "BorrowerName": {
            "type": "string",
            "description": "Full legal name of the primary mortgage borrower as it appears on government-issued ID. Format: FirstName LastName or LastName, FirstName.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "BorrowerSIN": {
            "type": "string",
            "description": "Numéro de sécurité sociale de l'emprunteur principal (format NIR français : X XX XX XX XXX XXX XX). Masquer si présent pour confidentialité.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "DateOfBirth": {
            "type": "date",
            "description": "Borrower's date of birth in format YYYY-MM-DD or DD/MM/YYYY.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "CoBorrowerName": {
            "type": "string",
            "description": "Full legal name of the co-borrower/co-applicant if present.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "MaritalStatus": {
            "type": "string",
            "description": "Marital status: Single, Married, Common-law, Separated, Divorced, Widowed.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "CreditScore": {
            "type": "number",
            "description": "Score de crédit de l'emprunteur (Banque de France, scoring interne). Scores de 0 à 1000 selon les modèles.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Employment & Income =====
        "EmploymentStatus": {
            "type": "string",
            "description": "Current employment status: Permanent Full-Time, Permanent Part-Time, Contract, Self-Employed, Retired, Other.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "EmployerName": {
            "type": "string",
            "description": "Name of current employer or business name if self-employed.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "OccupationTitle": {
            "type": "string",
            "description": "Job title or occupation of the borrower.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "EmploymentStartDate": {
            "type": "date",
            "description": "Start date of current employment in YYYY-MM-DD format.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "AnnualIncome": {
            "type": "string",
            "description": "Total annual gross income of borrower in CAD. May include salary, bonus, commissions, rental income.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "BaseSalary": {
            "type": "string",
            "description": "Base annual salary excluding bonuses and commissions.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "BonusIncome": {
            "type": "string",
            "description": "Annual bonus income (subject to 50% haircut per policy).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "CommissionIncome": {
            "type": "string",
            "description": "Annual commission income (subject to 50% haircut per policy).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "RentalIncome": {
            "type": "string",
            "description": "Monthly or annual rental income from investment properties.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "OtherIncome": {
            "type": "string",
            "description": "Other income sources: pension, disability, child support, investment income.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Property Information =====
        "PropertyAddress": {
            "type": "string",
            "description": "Full civic address of the property being financed including street number, street name, unit, city, province, postal code.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "PropertyType": {
            "type": "string",
            "description": "Type of property: Single-Family Detached, Semi-Detached, Townhouse, Condominium, Multi-Unit (2-4 units), Mobile Home.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "PropertyOccupancy": {
            "type": "string",
            "description": "Intended occupancy: Owner-Occupied, Second Home, Investment/Rental Property.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "PurchasePrice": {
            "type": "string",
            "description": "Purchase price of the property in CAD.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "AppraisedValue": {
            "type": "string",
            "description": "Professional appraisal value of the property in CAD.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "PropertyTaxesAnnual": {
            "type": "string",
            "description": "Annual property taxes in CAD.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "CondoFees": {
            "type": "string",
            "description": "Monthly condominium fees (if applicable).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "HeatingCostsMonthly": {
            "type": "string",
            "description": "Estimated monthly heating costs.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Loan Details =====
        "RequestedLoanAmount": {
            "type": "string",
            "description": "Requested mortgage amount in CAD.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "DownPaymentAmount": {
            "type": "string",
            "description": "Down payment amount in CAD.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "DownPaymentPercentage": {
            "type": "string",
            "description": "Down payment as percentage of purchase price.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "DownPaymentSource": {
            "type": "string",
            "description": "Source de l'apport personnel : Épargne, Donation familiale, PEL/CEL, Vente d'un bien, Prêt à taux zéro (PTZ), Autre.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "LoanType": {
            "type": "string",
            "description": "Type de prêt : Acquisition résidence principale, Investissement locatif, Résidence secondaire, Rachat de crédit.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "AmortizationYears": {
            "type": "number",
            "description": "Durée demandée du prêt en années (max 25 ans selon recommandations HCSF, + 2 ans de différé possible).",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "ContractRate": {
            "type": "string",
            "description": "Mortgage interest rate offered (contract rate) as percentage.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "RateTerm": {
            "type": "string",
            "description": "Interest rate term: Variable, 1-year, 2-year, 3-year, 5-year, 7-year, 10-year fixed.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Liabilities & Debts =====
        "OtherDebtsMonthly": {
            "type": "string",
            "description": "Total monthly debt obligations: car loans, credit cards, lines of credit, student loans, other mortgages.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "CreditCardBalances": {
            "type": "string",
            "description": "Outstanding credit card balances.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "AutoLoanPayment": {
            "type": "string",
            "description": "Monthly auto loan payment.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        "StudentLoanPayment": {
            "type": "string",
            "description": "Monthly student loan payment.",
            "method": "extract",
            "estimateSourceAndConfidence": True
        },
        
        # ===== Calculated Ratios (Generated) =====
        "GrossDebtServiceRatio": {
            "type": "string",
            "description": "Taux d'endettement : Charges totales / Revenus nets. Limite HCSF : 35%.",
            "method": "generate",
            "estimateSourceAndConfidence": True
        },
        "TotalDebtServiceRatio": {
            "type": "string",
            "description": "Taux d'endettement global : (Charges immobilières + Autres dettes) / Revenus nets. Limite HCSF : 35%.",
            "method": "generate",
            "estimateSourceAndConfidence": True
        },
        "LoanToValueRatio": {
            "type": "string",
            "description": "LTV ratio: Loan Amount/Property Value. Max 80% for conventional, 95% for insured.",
            "method": "generate",
            "estimateSourceAndConfidence": True
        },
        "QualifyingRate": {
            "type": "string",
            "description": "Taux d'usure applicable publié par la Banque de France. Le TAEG du prêt ne doit pas dépasser ce seuil.",
            "method": "generate",
            "estimateSourceAndConfidence": True
        },
        "StressTestGDS": {
            "type": "string",
            "description": "GDS calculated at the qualifying rate (stress test).",
            "method": "generate",
            "estimateSourceAndConfidence": True
        },
        "StressTestTDS": {
            "type": "string",
            "description": "TDS calculated at the qualifying rate (stress test).",
            "method": "generate",
            "estimateSourceAndConfidence": True
        }
    }
}

MORTGAGE_DEFAULT_PROMPTS = {
    "application_summary": {
        "borrower_profile": """Analyser les documents du dossier de prêt immobilier et extraire un profil complet de l'emprunteur :

- Informations personnelles (nom, date de naissance, situation familiale)
- Détails de l'emploi et sources de revenus (CDI, CDD, indépendant)
- Informations sur le bien immobilier et le projet d'acquisition
- Caractéristiques du prêt et apport personnel
- Dettes et charges existantes (crédits en cours, pensions alimentaires)

Retourner un JSON structuré avec les détails complets de l'emprunteur.""",
        
        "income_analysis": """Analyser tous les justificatifs de revenus (bulletins de salaire, avis d'imposition, attestation employeur) et fournir :

- Salaire net mensuel vérifié (avant impôt)
- Revenus variables (primes, commissions) avec décote applicable
- Revenus d'activité indépendante (moyenne 3 dernières années si applicable)
- Revenus locatifs ou autres revenus (pondérés à 70% selon les pratiques bancaires)
- Calcul du revenu mensuel qualifiant
- Vérification de la cohérence des revenus entre les documents

Signaler toute incohérence entre les revenus déclarés et vérifiés.""",
        
        "ratio_calculation": """Calculer les ratios d'endettement conformément aux recommandations du HCSF :

1. Taux d'endettement : Charges / Revenus nets
   - Mensualité du prêt (capital + intérêts + assurance emprunteur)
   - Taxe foncière (mensualisation)
   - Charges de copropriété (si applicable)
   - Autres crédits en cours

2. Reste à vivre : Revenus nets - Charges totales
   - Minimum recommandé selon la composition du foyer

3. Ratio LTV (Loan-to-Value) : Montant du prêt / Valeur du bien

4. Taux d'usure : Vérifier que le TAEG ne dépasse pas le taux d'usure en vigueur (publié par la Banque de France)

Retourner tous les ratios en pourcentages avec comparaison aux limites HCSF (taux d'endettement ≤35%, durée ≤25 ans).""",
        
        "risk_assessment": """Effectuer une évaluation complète des risques incluant :

- Vérification de la cohérence des revenus
- Signaux de fraude (montants arrondis, incohérences emploi/revenus)
- Conformité LCB-FT (lutte contre le blanchiment — dépôts en espèces importants, transactions structurées)
- Facteurs de risque crédit (historique FICP/FCC, incidents bancaires, taux d'utilisation)
- Risque immobilier (surévaluation du bien, transaction entre parties liées, zone géographique)

Agréger les signaux de risque et fournir un niveau de risque global : Faible, Modéré ou Élevé.""",
        
        "recommendation": """Sur la base de l'analyse complète, fournir une recommandation de souscription :

DÉCISION : APPROUVER | RÉFÉRER | REFUSER

JUSTIFICATION :
- Taux d'endettement : [valeur]% (limite HCSF 35%)
- Reste à vivre : [montant]€ (minimum recommandé [seuil]€)
- Ratio LTV : [valeur]%
- Durée du prêt : [durée] ans (limite HCSF 25 ans + 2 ans différé)
- TAEG vs taux d'usure : [TAEG]% vs [usure]%
- Niveau de risque : Faible/Modéré/Élevé

CONDITIONS (si applicable) :
- Lister les conditions d'approbation (caution, hypothèque, assurance emprunteur)

PROCHAINES ÉTAPES :
- Actions requises de l'emprunteur/courtier/analyste

Être précis et référencer les recommandations HCSF et la réglementation applicable."""
    }
}



# =============================================================================
# PERSONA REGISTRY
# =============================================================================

PERSONA_CONFIGS: Dict[PersonaType, PersonaConfig] = {
    PersonaType.UNDERWRITING: PersonaConfig(
        id="underwriting",
        name="Underwriting",
        description="Life insurance underwriting workbench for processing applications and medical documents",
        icon="📋",
        color="#6366f1",  # Indigo
        field_schema=UNDERWRITING_FIELD_SCHEMA,
        default_prompts=UNDERWRITING_DEFAULT_PROMPTS,
        custom_analyzer_id="healthUnderwritingAnalyzer",
        enabled=True,
    ),
    PersonaType.LIFE_HEALTH_CLAIMS: PersonaConfig(
        id="life_health_claims",
        name="Life & Health Claims",
        description="Health insurance claims processing workbench for medical claims, eligibility verification, and benefits adjudication",
        icon="🏥",
        color="#0891b2",  # Cyan
        field_schema=LIFE_HEALTH_CLAIMS_FIELD_SCHEMA,
        default_prompts=LIFE_HEALTH_CLAIMS_DEFAULT_PROMPTS,
        custom_analyzer_id="lifeHealthClaimsAnalyzer",
        enabled=True,
    ),
    PersonaType.AUTOMOTIVE_CLAIMS: PersonaConfig(
        id="automotive_claims",
        name="Automotive Claims",
        description="Multimodal automotive claims workbench for vehicle damage assessment with image, video, and document processing",
        icon="🚗",
        color="#dc2626",  # Red
        field_schema=AUTOMOTIVE_CLAIMS_FIELD_SCHEMA,
        default_prompts=AUTOMOTIVE_CLAIMS_DEFAULT_PROMPTS,
        custom_analyzer_id="autoClaimsDocAnalyzer",
        enabled=True,
        image_analyzer_id="autoClaimsImageAnalyzer",
        video_analyzer_id="autoClaimsVideoAnalyzer",
    ),
    # Legacy P&C Claims - alias to Automotive Claims
    PersonaType.PROPERTY_CASUALTY_CLAIMS: PersonaConfig(
        id="property_casualty_claims",
        name="Property & Casualty Claims (Legacy)",
        description="Legacy P&C claims - use Automotive Claims instead",
        icon="🚗",
        color="#dc2626",  # Red
        field_schema=AUTOMOTIVE_CLAIMS_FIELD_SCHEMA,
        default_prompts=AUTOMOTIVE_CLAIMS_DEFAULT_PROMPTS,
        custom_analyzer_id="autoClaimsDocAnalyzer",
        enabled=False,  # Disabled - replaced by Automotive Claims
    ),
    PersonaType.CLAIMS: PersonaConfig(
        id="claims",
        name="Claims (Legacy)",
        description="Legacy claims persona - use Life & Health Claims or Property & Casualty Claims instead",
        icon="🏥",
        color="#0891b2",  # Cyan
        field_schema=CLAIMS_FIELD_SCHEMA,
        default_prompts=CLAIMS_DEFAULT_PROMPTS,
        custom_analyzer_id="claimsAnalyzer",
        enabled=False,  # Disabled - replaced by specific claims personas
    ),
    PersonaType.MORTGAGE_UNDERWRITING: PersonaConfig(
        id="mortgage_underwriting",
        name="Souscription Hypothécaire",
        description="Souscription de crédit immobilier résidentiel français — conformité HCSF",
        icon="🏠",
        color="#059669",  # Emerald
        field_schema=MORTGAGE_FIELD_SCHEMA,
        default_prompts=MORTGAGE_DEFAULT_PROMPTS,
        custom_analyzer_id="mortgageDocAnalyzer",
        enabled=True,
    ),
    PersonaType.MORTGAGE: PersonaConfig(
        id="mortgage_underwriting",  # Maps to MORTGAGE_UNDERWRITING
        name="Souscription Hypothécaire",
        description="Souscription de crédit immobilier résidentiel français — conformité HCSF",
        icon="🏠",
        color="#059669",  # Emerald
        field_schema=MORTGAGE_FIELD_SCHEMA,
        default_prompts=MORTGAGE_DEFAULT_PROMPTS,
        custom_analyzer_id="mortgageDocAnalyzer",
        enabled=True,  # Now enabled
    ),
    PersonaType.HABITATION_CLAIMS: PersonaConfig(
        id="habitation_claims",
        name="Sinistres Habitation",
        description="Traitement des sinistres habitation — dégâts des eaux, tempêtes, catastrophes naturelles",
        icon="🏠",
        color="#2563eb",  # Blue
        field_schema=UNDERWRITING_FIELD_SCHEMA,  # Reuse underwriting schema for field extraction
        default_prompts={
            "damage_assessment": {
                "visual_damage_analysis": """Analyser les documents et photos du sinistre habitation et fournir :

- Description des dommages constatés (localisation, étendue, gravité)
- Classification du type de sinistre (dégâts des eaux, tempête, incendie, vol, etc.)
- Estimation de la sévérité des dommages (mineur, modéré, important, majeur)
- Vérification de la cohérence entre la déclaration et les preuves visuelles
- Identification des dommages préexistants éventuels

Retourner un JSON structuré avec les zones de dommages, les estimations et les incohérences.""",
            },
            "liability_assessment": {
                "coverage_verification": """Vérifier la couverture du sinistre selon les Conditions Générales Habitation :

- Le sinistre est-il couvert par la garantie ? (DDE, tempête, incendie, RC, vol)
- Y a-t-il des exclusions applicables ?
- Quelle franchise s'applique ? (franchise contractuelle ; en France, franchise DDE 250€)
- Sinistre en France uniquement : la convention IRSI s'applique-t-elle ? (dégâts des eaux inter-immeubles)
- Sinistre en France uniquement : le sinistre relève-t-il du régime Cat-Nat ?

Hors de France, ne pas traiter la convention IRSI ni le régime Cat-Nat : les omettre de la réponse.

Retourner un JSON avec le statut de couverture, les articles applicables et la franchise.""",
            },
            "payout_recommendation": {
                "settlement_analysis": """Sur la base de l'analyse des dommages et de la vérification de couverture, recommander un règlement :

- Montant estimé des réparations (basé sur les devis et l'évaluation)
- Franchise applicable à déduire
- Montant d'indemnisation recommandé
- Nécessité d'une expertise complémentaire (si montant > 5 000 dans la devise du dossier)
- Recours possible contre un tiers (responsabilité d'un tiers ; en France, convention IRSI)

Retourner un JSON avec le montant recommandé, la franchise et les conditions.""",
            },
        },
        custom_analyzer_id="habitationClaimsAnalyzer",
        image_analyzer_id="habitationClaimsImageAnalyzer",
        enabled=True,
    ),
}


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

def normalize_persona_id(persona_id: str) -> str:
    """Normalize persona ID, handling legacy aliases.
    
    Args:
        persona_id: The persona ID to normalize
        
    Returns:
        The normalized persona ID (e.g., 'claims' -> 'life_health_claims',
        'mortgage' -> 'mortgage_underwriting')
    """
    if not persona_id:
        return persona_id
    lower = persona_id.lower()
    if lower == 'claims':
        return 'life_health_claims'
    if lower == 'mortgage':
        return 'mortgage_underwriting'
    return persona_id


def get_persona_config(persona_id: str) -> PersonaConfig:
    """Get configuration for a specific persona by ID."""
    try:
        # Handle legacy 'claims' mapping to life_health_claims
        persona_id = normalize_persona_id(persona_id)
        persona_type = PersonaType(persona_id.lower())
        return PERSONA_CONFIGS[persona_type]
    except (ValueError, KeyError):
        raise ValueError(f"Unknown persona: {persona_id}. Valid options: {[p.value for p in PersonaType if p != PersonaType.CLAIMS]}")


def list_personas() -> List[Dict[str, Any]]:
    """List all available personas with their metadata."""
    return [
        {
            "id": config.id,
            "name": config.name,
            "description": config.description,
            "icon": config.icon,
            "color": config.color,
            "enabled": config.enabled,
        }
        for config in PERSONA_CONFIGS.values()
        if config.id != "claims"  # Exclude legacy claims persona from list
    ]


def get_field_schema(persona_id: str, media_type: str = "document") -> Dict[str, Any]:
    """Get the field extraction schema for a persona.
    
    Args:
        persona_id: The persona ID (e.g., 'automotive_claims')
        media_type: The media type ('document', 'image', or 'video')
    
    Returns:
        The appropriate field schema for the persona and media type
    """
    config = get_persona_config(persona_id)
    
    # For automotive claims, return media-specific schemas
    if persona_id == "automotive_claims":
        if media_type == "image":
            return AUTOMOTIVE_CLAIMS_IMAGE_FIELD_SCHEMA
        elif media_type == "video":
            return AUTOMOTIVE_CLAIMS_VIDEO_FIELD_SCHEMA
    
    # Default to the persona's main field schema
    return config.field_schema


def get_default_prompts(persona_id: str) -> Dict[str, Dict[str, str]]:
    """Get the default prompts for a persona."""
    config = get_persona_config(persona_id)
    return config.default_prompts


def get_custom_analyzer_id(persona_id: str) -> str:
    """Get the custom analyzer ID for a persona."""
    config = get_persona_config(persona_id)
    return config.custom_analyzer_id
