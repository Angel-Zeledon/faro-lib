//! `cash_service.parse_payment_terms_days`: credit days from the free text of a
//! supplier's payment terms, or `None` when the text names no usable number.
//!
//! The rule order is the Python one (immediate payment, instalment schedules,
//! months, fortnights, then the first number once percentages are removed).
//! The patterns are written in lower case and applied to the lower-cased text,
//! where Python uses IGNORECASE.

use std::sync::OnceLock;

use regex::Regex;

use crate::pycompat::py_strip;

const MAX_CREDIT_DAYS: i64 = 365;

fn re(cell: &'static OnceLock<Regex>, pattern: &str) -> &'static Regex {
    cell.get_or_init(|| Regex::new(pattern).expect("static pattern"))
}

/// `int(digits)` clamped to the credit ceiling; a run too long for i64 is
/// necessarily past it.
fn clamp_days(digits: &str, times: i64) -> i64 {
    match digits.parse::<i64>() {
        Ok(n) => n.saturating_mul(times).min(MAX_CREDIT_DAYS),
        Err(_) => MAX_CREDIT_DAYS,
    }
}

pub fn parse_payment_terms_days(text: Option<&str>) -> Option<i64> {
    static IMMEDIATE: OnceLock<Regex> = OnceLock::new();
    static INSTALMENTS: OnceLock<Regex> = OnceLock::new();
    static MONTHS: OnceLock<Regex> = OnceLock::new();
    static PERCENT: OnceLock<Regex> = OnceLock::new();
    static NUMBER: OnceLock<Regex> = OnceLock::new();

    let raw = py_strip(text?).to_lowercase();
    if raw.is_empty() {
        return None;
    }
    if re(&IMMEDIATE, r"contado|cash|anticip|adelant|prepag|inmediat|contra\s?entrega|\bcod\b").is_match(&raw) {
        return Some(0);
    }
    if re(&INSTALMENTS, r"\d+\s*[x/×-]\s*\d+").is_match(&raw) {
        return None;
    }
    if let Some(c) = re(&MONTHS, r"(\d+)\s*mes").captures(&raw) {
        return Some(clamp_days(&c[1], 30));
    }
    if raw.contains("quincen") {
        return Some(15);
    }
    let no_percent = re(&PERCENT, r"\d+\s*%").replace_all(&raw, " ");
    re(&NUMBER, r"\d+").find(&no_percent).map(|m| clamp_days(m.as_str(), 1))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn follows_the_documented_rule_order() {
        let p = |s: &str| parse_payment_terms_days(Some(s));
        assert_eq!(p("Contado"), Some(0));
        assert_eq!(p("pago de contado a 8 dias"), Some(0));
        assert_eq!(p("50% anticipo"), Some(0));
        assert_eq!(p("contra entrega"), Some(0));
        assert_eq!(p("COD"), Some(0));
        assert_eq!(p("2x30"), None);
        assert_eq!(p("30/60/90"), None);
        assert_eq!(p("2 meses"), Some(60));
        assert_eq!(p("quincenal"), Some(15));
        assert_eq!(p("Net 30"), Some(30));
        assert_eq!(p("50% a 30 dias"), Some(30));
        assert_eq!(p("50%"), None);
        assert_eq!(p("3000 dias"), Some(365));
        assert_eq!(p("a convenir"), None);
        assert_eq!(p("   "), None);
        assert_eq!(parse_payment_terms_days(None), None);
    }
}
