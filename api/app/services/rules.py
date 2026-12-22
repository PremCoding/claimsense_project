from datetime import date, timedelta
DOCS={("MOTOR","collision"): ["repair_estimate","driving_licence","registration_certificate"],("MOTOR","flood"): ["repair_estimate","registration_certificate","photos"],("MOTOR","theft"): ["fir","registration_certificate","original_keys"],("HOME","burst_pipe"): ["photos","invoice_or_estimate"],("HOME","fire"): ["photos","invoice_or_estimate","fire_brigade_report"],("HOME","burglary"): ["fir","invoice_or_estimate"],("TRAVEL","trip_cancellation"): ["medical_certificate","booking_invoice"],("TRAVEL","baggage_delay"): ["airline_pir"],("TRAVEL","medical_abroad"): ["hospital_bill","discharge_summary"]}
COVER={("MOTOR","collision"):"MOTOR-2.1",("MOTOR","flood"):"MOTOR-2.2",("MOTOR","theft"):"MOTOR-2.3",("HOME","burst_pipe"):"HOME-2.1",("HOME","fire"):"HOME-2.2",("HOME","burglary"):"HOME-2.3",("TRAVEL","trip_cancellation"):"TRAVEL-2.1",("TRAVEL","baggage_delay"):"TRAVEL-2.2",("TRAVEL","medical_abroad"):"TRAVEL-2.3"}
def d(s): return date.fromisoformat(s)
def fraud_indicators(claim,policy,history):
    incident=d(claim["incident_date"]); inception=d(policy["inception_date"])
    a=0 <= (incident-inception).days <= 15
    start=incident-timedelta(days=365)
    b=sum(1 for h in history if h["customer_id"]==claim["customer_id"] and start <= d(h["date"]) < incident)>=3
    c=(d(claim["reported_date"])-incident).days>30
    return [x for x,v in zip(["a","b","c"],[a,b,c]) if v]
def payout(claim,policy):
    product=claim["product"]; kind=claim["claim_type"]; si=int(policy["sum_insured"]); breakdown={}
    if product=="MOTOR":
        if kind=="theft": gross=si; breakdown={"idv":si}
        else:
            age=float(claim.get("vehicle",{}).get("age_years",0)); dep=0 if age<1 else .15 if age<3 else .30 if age<5 else .50
            est=claim.get("estimate",{}); parts=int(est.get("parts",0)); labour=int(est.get("labour",0)); after=round(parts*(1-dep))+labour
            capped=min(after,si); gross=max(capped-2500,0); breakdown={"parts":parts,"depreciation_rate":dep,"depreciated_parts":round(parts*(1-dep)),"labour":labour,"pre_cap":after,"idv_cap":si,"deductible":2500}
            return max(round(gross),0),breakdown
        deductible=2500
    elif product=="HOME":
        jewel=sum(int(x["amount"]) for x in claim.get("items",[]) if x.get("category")=="jewellery")
        other=sum(int(x["amount"]) for x in claim.get("items",[]) if x.get("category")!="jewellery")
        covered=other+min(jewel,50000); capped=min(covered,si); deductible=5000
        breakdown={"non_jewellery":other,"jewellery_claimed":jewel,"jewellery_capped":min(jewel,50000),"sum_insured_cap":si,"deductible":deductible}
        return max(round(capped-deductible),0),breakdown
    else:
        if kind=="baggage_delay":
            return (5000 if int(claim.get("trip",{}).get("baggage_delay_hours",0))>=12 else 0),{"fixed_benefit":5000,"deductible":0}
        gross=min(int(claim.get("claimed_amount",0)),si); deductible=2000
        breakdown={"claimed_amount":int(claim.get("claimed_amount",0)),"sum_insured_cap":si,"deductible":deductible}
        return max(round(gross-deductible),0),breakdown
    return max(round(gross-deductible),0),{**breakdown,"deductible":deductible}


def infer_exclusion_from_claim(claim, policy):
    """Return an exclusion only when structured claim evidence clearly matches wording.

    This deterministic backstop avoids depending on an LLM to recognize explicit
    exclusion facts. It deliberately requires strong, policy-specific evidence.
    """
    import re
    text = str(claim.get("claimant_statement", "")).lower()
    product = claim.get("product")
    kind = claim.get("claim_type")

    if product == "HOME":
        if kind in ("burglary", "burst_pipe"):
            long_absence = (
                re.search(r"\b(?:more than|over|around|about|approximately)?\s*(\d{2,3})\s*days?\b", text)
                and re.search(r"\b(?:away|abroad|unoccupied|locked up|locked|vacant)\b", text)
            )
            months_absence = re.search(r"\b(?:three|3|four|4) months?\b", text) and re.search(r"\b(?:away|abroad|unoccupied|locked|vacant)\b", text)
            m = re.search(r"\b(\d{2,3})\s*days?\b", text)
            if (m and int(m.group(1)) > 60 and re.search(r"\b(?:away|abroad|unoccupied|locked up|locked|vacant)\b", text)) or months_absence:
                return "HOME-4.2"
        if re.search(r"\b(?:gradual|continued|over time|long[- ]term)\b.{0,50}\b(?:leak|leakage|seepage)\b|\b(?:leak|leakage|seepage)\b.{0,50}\b(?:gradual|continued|over time)\b", text):
            return "HOME-4.1"
        if re.search(r"\b(?:wear and tear|rust|mould|mold|gradual deterioration)\b", text):
            return "HOME-4.3"

    if product == "MOTOR":
        if re.search(r"\b(?:delivery|food deliveries|ride[- ]?hailing|uber|ola|hire or reward|commercial use)\b", text):
            return "MOTOR-4.3"
        if re.search(r"\b(?:no|without|invalid|expired|did not have)\b.{0,35}\b(?:driving )?licen[cs]e\b", text):
            return "MOTOR-4.2"
        if re.search(r"\b(?:alcohol|drunk|intoxicated|under the influence|drugs)\b", text):
            return "MOTOR-4.1"
        if re.search(r"\b(?:mechanical breakdown|electrical breakdown|wear and tear|gradual deterioration)\b", text):
            return "MOTOR-4.4"

    if product == "TRAVEL":
        if re.search(r"\b(?:scuba diving|paragliding|skydiving|bungee jumping)\b", text):
            return "TRAVEL-4.2"
        if re.search(r"\b(?:pre[- ]existing|long[- ]standing|previously diagnosed|diagnosed before|treatment since|history of)\b", text):
            return "TRAVEL-4.1"
        years = [int(x) for x in re.findall(r"\b(?:19|20)\d{2}\b", text)]
        if years and min(years) < int(str(policy.get("inception_date", "9999"))[:4]) and kind in ("trip_cancellation", "medical_abroad"):
            return "TRAVEL-4.1"
    return None


def apply_rules(claim,policy,history,exclusion_clause=None):
    fraud=fraud_indicators(claim,policy,history)
    if len(fraud)>=2:return "REFER_SIU","GEN-3.1",[],0,{},fraud
    incident=d(claim["incident_date"])
    if not d(policy["inception_date"])<=incident<=d(policy["expiry_date"]):return "NOT_COVERED","GEN-1.1",[],0,{},fraud
    if claim["product"]=="TRAVEL" and claim["claim_type"]=="baggage_delay" and int(claim.get("trip",{}).get("baggage_delay_hours",0))<12:return "NOT_COVERED","TRAVEL-2.2",[],0,{},fraud
    if exclusion_clause:return "NOT_COVERED",exclusion_clause,[],0,{},fraud
    missing=sorted(set(DOCS[(claim["product"],claim["claim_type"])])-set(claim.get("documents_received",[])))
    if missing:return "NEEDS_INFO","GEN-2.1",missing,0,{},fraud
    amount,breakdown=payout(claim,policy)
    supporting=[COVER[(claim["product"],claim["claim_type"])]]
    if claim["product"]=="MOTOR":supporting += ["MOTOR-5.1"] if claim["claim_type"]=="theft" else ["MOTOR-5.1","MOTOR-5.2","MOTOR-5.3"]
    elif claim["product"]=="HOME":supporting += ["HOME-5.1","HOME-5.2","HOME-5.3"]
    else:supporting += ["TRAVEL-5.1","TRAVEL-5.2"]
    return "COVERED",supporting[0],[],amount,breakdown,fraud
