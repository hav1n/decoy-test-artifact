//! Prover-side benchmark for TRACE/ONTR-style inner-product arguments over a trace commitment.
//!
//! Measures the quantity ONTR builds on — non-amortizability — directly:
//!   * `shared`  : n identities prove knowledge of the SAME trace with a COMMON Fiat–Shamir
//!                 challenge (the pre-ONTR situation): the folding is done once and reused.
//!   * `bound`   : n identities, each with its public key in the FS seed (ONTR): folding differs
//!                 per identity, so prover work is ~n× (no shared prefix).
//! Also reports the single-prover cost T(N) for the cost-frontier table.
//!
//! Construction (Bulletproofs-style IPA on bn254, Pedersen vector commitment, no ZK):
//!   C = <E, G> + <s, H>-free variant: C = sum E_i * G_i. Prover folds (E, G) log N times with
//!   challenge x_j = H(seed || j || L_j || R_j), publishing L_j, R_j. seed = H(C) for `shared`,
//!   seed = H(C || pk) for `bound`. This mirrors ONTR's θ = H(C_E, pk, v, blockhash).
//!
//! Output: one JSON line per configuration.

use ark_bn254::{Fr, G1Affine, G1Projective};
use ark_ec::{CurveGroup, VariableBaseMSM};
use ark_ff::{PrimeField, UniformRand, Field};
use ark_serialize::CanonicalSerialize;
use rayon::prelude::*;
use sha3::{Digest, Keccak256};
use std::time::Instant;

fn hash_to_fr(parts: &[&[u8]]) -> Fr {
    let mut h = Keccak256::new();
    for p in parts { h.update(p); }
    Fr::from_le_bytes_mod_order(&h.finalize())
}

fn ser<T: CanonicalSerialize>(x: &T) -> Vec<u8> {
    let mut v = Vec::new(); x.serialize_compressed(&mut v).unwrap(); v
}

/// One full IPA prover run. Returns (L,R) pairs count and the final scalar (unused).
fn ipa_prove(e: &[Fr], g: &[G1Affine], seed: &[u8]) -> usize {
    let mut a: Vec<Fr> = e.to_vec();
    let mut gv: Vec<G1Affine> = g.to_vec();
    let mut rounds = 0usize;
    let mut transcript = seed.to_vec();
    while a.len() > 1 {
        let n = a.len() / 2;
        let (al, ar) = a.split_at(n);
        let (gl, gr) = gv.split_at(n);
        let l = G1Projective::msm(gr, al).unwrap().into_affine();
        let r = G1Projective::msm(gl, ar).unwrap().into_affine();
        transcript.extend(ser(&l)); transcript.extend(ser(&r));
        let x = hash_to_fr(&[&transcript, &(rounds as u64).to_le_bytes()]);
        let xinv = x.inverse().unwrap();
        // fold a' = al*x + ar*x^-1 ; g' = gl*x^-1 + gr*x
        let a2: Vec<Fr> = al.iter().zip(ar).map(|(p, q)| *p * x + *q * xinv).collect();
        let g2: Vec<G1Affine> = gl.par_iter().zip(gr.par_iter())
            .map(|(p, q)| (G1Projective::from(*p) * xinv + G1Projective::from(*q) * x).into_affine())
            .collect();
        a = a2; gv = g2; rounds += 1;
    }
    rounds
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let log_n_max: u32 = args.get(1).map(|s| s.parse().unwrap()).unwrap_or(12);
    let identities: Vec<usize> = vec![1, 2, 4, 8];
    let mut rng = ark_std::test_rng();

    for log_n in 8..=log_n_max {
        let n = 1usize << log_n;
        let g: Vec<G1Affine> = (0..n).map(|_| G1Projective::rand(&mut rng).into_affine()).collect();
        let e: Vec<Fr> = (0..n).map(|_| Fr::rand(&mut rng)).collect();
        let c = G1Projective::msm(&g, &e).unwrap().into_affine();
        let c_bytes = ser(&c);

        // single prover
        let t0 = Instant::now();
        let rounds = ipa_prove(&e, &g, &c_bytes);
        let t_single = t0.elapsed().as_secs_f64();

        for &k in &identities {
            let pks: Vec<Vec<u8>> = (0..k).map(|i| { let mut v = c_bytes.clone(); v.extend((i as u64).to_le_bytes()); Keccak256::digest(&v).to_vec() }).collect();
            // shared: one folding, then k signatures (signature cost ~0 here) -> measured as one proof
            let t1 = Instant::now();
            let _ = ipa_prove(&e, &g, &c_bytes);
            let t_shared = t1.elapsed().as_secs_f64();
            // bound: k independent foldings with pk-dependent seeds
            let t2 = Instant::now();
            for pk in &pks { let mut seed = c_bytes.clone(); seed.extend(pk); let _ = ipa_prove(&e, &g, &seed); }
            let t_bound = t2.elapsed().as_secs_f64();
            println!("{{\"log_n\":{},\"n\":{},\"identities\":{},\"rounds\":{},\"t_single_s\":{:.4},\"t_shared_s\":{:.4},\"t_bound_s\":{:.4},\"amortization_ratio\":{:.3}}}",
                     log_n, n, k, rounds, t_single, t_shared, t_bound, t_bound / t_shared);
        }
    }
}
