"""Interactive Streamlit deal room."""
import streamlit as st
import pandas as pd
from src.sec_edgar import build_primary_extracts
from src.market_data import fetch_nasdaq_primary
from src.stage1_fdd import run_stage1
from src.stage2_valuation import run_stage2
from src.stage2_lbo import run_lbo
from src.stage3_exit import run_stage3

st.set_page_config(page_title="Lear Deals Valuation & FDD Suite",layout="wide")
st.title("Lear Corporation — Deals, Valuation & FDD Suite")
sec=build_primary_extracts(False)
quotes=fetch_nasdaq_primary(False)
stage1=run_stage1(sec["annual"],sec["quarterly"])
quote=quotes.loc[quotes["Ticker"]=="LEA"].iloc[0]
sec["peers"]=sec["peers"].merge(quotes[["Ticker","ClosingPrice"]].rename(columns={"ClosingPrice":"MarketPrice"}),on="Ticker",how="left")
sec["peers"]["MarketCap"]=sec["peers"]["MarketPrice"]*sec["peers"]["DilutedShares"]
valuation=run_stage2(stage1,sec["peers"],quote)
lbo=run_lbo(stage1,valuation)
stage3=run_stage3(lbo)

tab1,tab2,tab3,tab4=st.tabs(["Buy-Side FDD & Forensics","Valuation & Football Field","PE LBO Lab","Exit Strategy & Waterfall"])
with tab1:
    st.metric("QoE-Adjusted EBITDA",f"${stage1['qoe_ebitda']:,.1f}M")
    st.dataframe(pd.DataFrame({"Adjustment":list(stage1["qoe_adjustments"].keys()),
                               "Amount ($M)":list(stage1["qoe_adjustments"].values())},
                              index=None),width="stretch")
    c1,c2,c3=st.columns(3)
    c1.metric("NWC Peg",f"${stage1['nwc_peg']:,.1f}M")
    c2.metric("Purchase True-Up",f"${stage1['purchase_true_up']:,.1f}M")
    c3.metric("FDD Net Debt",f"${stage1['fdd_net_debt']:,.1f}M")
with tab2:
    wacc=st.slider("WACC",0.06,0.12,valuation["wacc"],0.0020,format="{:.2%}")
    growth=st.slider("Terminal Growth",0.01,0.04,valuation["terminal_growth"],0.0020,format="{:.2%}")
    st.metric("DCF PGM Per Share",f"${valuation['price_pgm']:,.2f}")
    st.metric("Monte Carlo Upside",f"{valuation['prob_upside']:.1%}")
    peer_table=valuation["peer_comps"].select_dtypes(include=["number"]).copy()
    peer_table.insert(0,"Ticker",valuation["peer_comps"]["Ticker"].astype(str))
    st.dataframe(peer_table,width="stretch")
with tab3:
    entry=st.slider("Entry Multiple",6.0,10.0,8.0,0.25,format="{:.2f}x")
    leverage=st.slider("Leverage Turns",4.0,6.5,5.0,0.25,format="{:.2f}x")
    sofr=st.slider("SOFR",0.02,0.07,0.0365,0.0025,format="{:.2%}")
    lbo_live=run_lbo(stage1,valuation,entry,leverage,8.0,sofr)
    c1,c2,c3=st.columns(3)
    c1.metric("Gross IRR",f"{lbo_live['gross_irr']:.1%}")
    c2.metric("Gross MOIC",f"{lbo_live['gross_moic']:.2f}x")
    c3.metric("Entry Sponsor Equity",f"${lbo_live['sponsor_entry']:,.1f}M")
    schedule_table=lbo_live["schedule"].copy()
    for column in schedule_table.columns:
        schedule_table[column]=pd.to_numeric(schedule_table[column],errors="coerce").fillna(schedule_table[column])
    st.dataframe(schedule_table,width="stretch")
with tab4:
    premium=st.slider("Strategic Premium",0.0,0.03,0.01,0.0025,format="{:.2%}")
    ipo_discount=st.slider("IPO Discount",0.0,0.20,0.10,0.01,format="{:.2%}")
    carry=st.slider("GP Carry",0.10,0.30,0.20,0.01,format="{:.2%}")
    pref=st.slider("Preferred Return",0.06,0.12,0.08,0.01,format="{:.2%}")
    live=run_stage3(lbo,premium,ipo_discount,pref,False)
    rows=[{"Path":n,"Gross IRR":f"{r['GrossIRR']:.1%}","MOIC":f"{r['MOIC']:.2f}x"} for n,r in live["exits"].items()]
    st.dataframe(pd.DataFrame(rows),width="stretch")
