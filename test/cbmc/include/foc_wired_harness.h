#ifndef FOC_WIRED_HARNESS_H
#define FOC_WIRED_HARNESS_H

/*
 * Wired (cone-explicit) induction-step harnesses: foc_10a / 10b / 10c.
 *
 * foc_step_harness.h runs the WHOLE hand step and the whole X2C_Update() and lets CBMC slice. With the
 * multiplication abstraction (stubs/foc_mul_uf.c) that does not shrink the formula: every product of the step is a
 * call of the same memo table, so the table, and with it every call site, is in the cone of every property. Here the
 * two sides run only the statements the asserted property depends on:
 *
 *   hand:  the lines of foc_ctrl_step() (foc_ctrl.c) it depends on, in the same order, on the real s_ctrl;
 *   model: the X2C_Update_1() block updates it depends on, in X2C_Update_1()'s order (blocks of the cone only;
 *          the cone follows the input pointers of the generated X2C.c).
 *
 * Soundness of the restriction: a block update only reads the outputs of blocks wired to its inputs and its own state,
 * and the property reads only the blocks listed, so skipping the other blocks changes no value the property reads.
 * What must be checked by reading is that the list below is closed under "input wiring" and in update order; it is
 * a transcription (bench/foc_wired_native.sh runs these same harnesses natively, with random in-contract inputs and
 * random coupled states, against the real code and reports any assertion failure, as an independent check of the
 * transcription).
 *
 *   FOC_WIRED_STARTUP: start-up generator registers coupled after the step.
 *   FOC_WIRED_IDQ:     measured id, iq (Q31 and float outputs) equal.
 *   FOC_WIRED_CLARKE:  ia, ib conversion and Clarke: alpha and beta equal.
 *   FOC_WIRED_TRIG:    angle selection, sin and cos equal.
 *   FOC_WIRED_PARK:    Park and the id / iq conversion, for ANY (alpha, beta, sin, cos) shared by both sides (cut).
 *                      CLARKE, TRIG and PARK together are the cone of FOC_WIRED_IDQ, which as one formula is too big.
 *   FOC_WIRED_FAULT:   fault output and latch, for ANY (id, iq) shared by both sides (cut: composed with FOC_WIRED_IDQ
 *                      it gives the fault of the real step).
 *
 * Phase B (foc_10g, foc_11 .. foc_15, each a cut proof; cut values are one nondet value shared by both sides):
 *   FOC_WIRED_SPEED:   speed estimate: w_est (Q31 and float output) and the four speed-estimate registers.
 *   FOC_WIRED_RADIUS:  voltage circle radius (vdc conversion, vmax) and its negation (vmin).
 *   FOC_WIRED_DLOOP:   d current loop: PI_d (limits +-radius), decoupling feed-forward, vd; PI_d register.
 *                      cut: id, iq, w_est, radius, fault.
 *   FOC_WIRED_QLOOP:   q current loop: PI_q, feed-forward, vq; PI_q register. cut: id, iq, iq_ref, w_est, radius, fault.
 *   FOC_WIRED_SPEEDPI: speed PI and iq_ref; speed-PI register. cut: ramp output, w_est, fault.
 *   FOC_WIRED_VLIM:    voltage limit (L2Norm, Div, Mult). cut: vd, vq, radius.
 *   FOC_WIRED_BUS:     DC-bus compensation (two Div). cut: limited vd, vq, radius.
 *   FOC_WIRED_INVPC:   inverse Park and inverse Clarke. cut: compensated md, mq, sin, cos. (Too big as one formula in
 *                      900 s: the pieces below replace it.)
 *   FOC_WIRED_INVPARK:   inverse Park alone: cut md, mq, sin, cos; m_alpha and m_beta equal.
 *   FOC_WIRED_INVCLARKE: inverse Clarke alone: cut m_alpha, m_beta; the three phase voltages equal.
 *   FOC_WIRED_MINMAX:  min-max zero-sequence injection. cut: the three phase voltages.
 *   FOC_WIRED_DUTY:    duty saturation, active switch, float outputs. cut: injected phase voltages, fault.
 *
 * Every model-side list of phase B is a function wired_model_*() whose leading statements `M.x.Out = ...;` are the cut
 * (the producing blocks are not run) and whose Update calls are the cone, in X2C_Update_1() order.
 * bench/foc_wired_closure.py checks, from the generated X2C.c, that each list is closed under input wiring, in update
 * order, and that every cut value is asserted equal by another proof.
 */

#include <assert.h>

#include "foc_ctrl.c"
#include "foc_wired_hand.h"

#include "foc_contract.h"
#include "foc_state_map.h"

#include "X2C.h"

#define M (x2cModel.blocks)

/* inports, as mbd_foc_step() writes them */
static void wired_set_inports(const foc_ctrl_in_t *in)
{
    x2cModel.inports.bia = in->ia;
    x2cModel.inports.bib = in->ib;
    x2cModel.inports.bvdc = in->vdc;
    x2cModel.inports.bw_ref = in->w_ref;
    x2cModel.inports.btheta_enc = in->theta_enc;
    x2cModel.inports.benable = in->enable != 0u;
    x2cModel.inports.bclosed_loop = in->closed_loop != 0u;
}

#if defined(FOC_WIRED_STARTUP) || defined(FOC_WIRED_IDQ) || defined(FOC_WIRED_TRIG)
/* model: speed estimate and start-up generator (the blocks of sspeed, sangle, and the latch -> active_prev chain) */
static void wired_model_startup(void)
{
    LoopBreaker_Bool_Update(&M.sprot.bfault_prev);
    Delay_Bool_Update(&M.sspeed.bstarted);
    Real2Int_Float32_FiP32_Update(&M.sinp.bw_ref_q);
    TypeConv_Bool_FiP32_Update(&M.sspeed.bstarted_q);
    Saturation_FiP32_Update(&M.sinp.bw_ref_s);
    Delay_FiP32_Update(&M.sspeed.btheta_z);
    uSub_FiP32_Update(&M.sspeed.bdtheta);
    AutoSwitch_FiP32_Update(&M.sspeed.bdtheta_ok);
    Gain_FiP32_Update(&M.sspeed.bw_raw);
    PT1_FiP32_Update(&M.sspeed.bw_est);
    Not_Bool_Update(&M.sprot.bnfault_prev);
    And_Bool_Update(&M.sprot.bactive_prev);
    RateLimiter_FiP32_Update(&M.sangle.bw_ref_rl);
    uI_FiP32_Update(&M.sangle.btheta_ol);
}

/* hand: the same part of foc_ctrl_step() (foc_wired_hand.h); returns the angle selected by closed_loop */
static q31_t wired_hand_startup(const foc_ctrl_in_t *in)
{
    const q31_t w_est = hc_speed(in);
    const foc_startup_out_t startup = hc_startup(in, hc_speed_ref_in(in->w_ref), w_est);

    return hc_angle(in, &startup);
}
#endif

/* ---- phase B model-side cones. Leading `M.x.Out = v;` statements are the cut; the Update calls are in X2C_Update_1() order.
 * Block types: see mbd/foc/generated/X2C.c. ---------------------------------------------------------------------- */

#ifdef FOC_WIRED_SPEED
static void wired_model_speed(void)
{
    Delay_Bool_Update(&M.sspeed.bstarted);
    TypeConv_Bool_FiP32_Update(&M.sspeed.bstarted_q);
    Delay_FiP32_Update(&M.sspeed.btheta_z);
    uSub_FiP32_Update(&M.sspeed.bdtheta);
    AutoSwitch_FiP32_Update(&M.sspeed.bdtheta_ok);
    Gain_FiP32_Update(&M.sspeed.bw_raw);
    PT1_FiP32_Update(&M.sspeed.bw_est);
    Int2Real_FiP32_Float32_Update(&M.bw_est_f);
}
#endif

#ifdef FOC_WIRED_RADIUS
static void wired_model_radius(void)
{
    Real2Int_Float32_FiP32_Update(&M.sinp.bvdc_q);
    Saturation_FiP32_Update(&M.sinp.bvdc_s);
    Gain_FiP32_Update(&M.scurr.bvmax);
    Negation_FiP32_Update(&M.scurr.bvmin);
}
#endif

#ifdef FOC_WIRED_DLOOP
static void wired_model_dloop(q31_t id, q31_t iq, q31_t w_est, q31_t radius, bool fault)
{
    M.spark.bid.Out = id;
    M.spark.biq.Out = iq;
    M.sspeed.bw_est.Out = w_est;
    M.scurr.bvmax.Out = radius;
    M.sprot.bfault.Out = fault;
    Negation_FiP32_Update(&M.scurr.bvmin);
    Not_Bool_Update(&M.sprot.bnfault);
    And_Bool_Update(&M.sprot.bactive);
    Sub_FiP32_Update(&M.scurr.berr_d);
    Mult_FiP32_Update(&M.scurr.bw_iq);
    Gain_FiP32_Update(&M.scurr.bff_d);
    PILimit_FiP32_Update(&M.scurr.bpi_d);
    Add_FiP32_Update(&M.scurr.bvd);
}
#endif

#ifdef FOC_WIRED_QLOOP
static void wired_model_qloop(q31_t id, q31_t iq, q31_t iq_ref, q31_t w_est, q31_t radius, bool fault)
{
    M.spark.bid.Out = id;
    M.spark.biq.Out = iq;
    M.scurr.sw.bpi.Out = iq_ref;
    M.sspeed.bw_est.Out = w_est;
    M.scurr.bvmax.Out = radius;
    M.sprot.bfault.Out = fault;
    Negation_FiP32_Update(&M.scurr.bvmin);
    Gain_FiP32_Update(&M.scurr.bff_q_psi);
    Mult_FiP32_Update(&M.scurr.bw_id);
    Gain_FiP32_Update(&M.scurr.bff_q_l);
    Add_FiP32_Update(&M.scurr.bff_q);
    Not_Bool_Update(&M.sprot.bnfault);
    And_Bool_Update(&M.sprot.bactive);
    Sub_FiP32_Update(&M.scurr.berr_q);
    PILimit_FiP32_Update(&M.scurr.bpi_q);
    Add_FiP32_Update(&M.scurr.bvq);
}
#endif

#ifdef FOC_WIRED_SPEEDPI
static void wired_model_speedpi(q31_t ramp_out, q31_t w_est, bool fault)
{
    M.sangle.bw_ref_rl.Out = ramp_out;
    M.sspeed.bw_est.Out = w_est;
    M.sprot.bfault.Out = fault;
    Sub_FiP32_Update(&M.scurr.sw.berr);
    Not_Bool_Update(&M.sprot.bnfault);
    And_Bool_Update(&M.sprot.bactive);
    PILimit_FiP32_Update(&M.scurr.sw.bpi);
}
#endif

#ifdef FOC_WIRED_VLIM
static void wired_model_vlim(q31_t vd, q31_t vq, q31_t radius)
{
    M.scurr.bvd.Out = vd;
    M.scurr.bvq.Out = vq;
    M.scurr.bvmax.Out = radius;
    L2Norm_FiP32_Update(&M.svlim.bv_mag);
    Div_FiP32_Update(&M.svlim.bscale);
    Mult_FiP32_Update(&M.svlim.bvd_l);
    Mult_FiP32_Update(&M.svlim.bvq_l);
}
#endif

#ifdef FOC_WIRED_BUS
static void wired_model_bus(q31_t vd_l, q31_t vq_l, q31_t radius)
{
    M.svlim.bvd_l.Out = vd_l;
    M.svlim.bvq_l.Out = vq_l;
    M.scurr.bvmax.Out = radius;
    Div_FiP32_Update(&M.svlim.bmd);
    Div_FiP32_Update(&M.svlim.bmq);
}
#endif

#ifdef FOC_WIRED_INVPC
static void wired_model_invpc(q31_t md, q31_t mq, q31_t sin, q31_t cos)
{
    M.svlim.bmd.Out = md;
    M.svlim.bmq.Out = mq;
    M.spark.bsin.Out = sin;
    M.spark.bcos.Out = cos;
    Mult_FiP32_Update(&M.smod.bd_c);
    Mult_FiP32_Update(&M.smod.bd_s);
    Mult_FiP32_Update(&M.smod.bq_c);
    Mult_FiP32_Update(&M.smod.bq_s);
    Sub_FiP32_Update(&M.smod.bm_alpha);
    Add_FiP32_Update(&M.smod.bm_beta);
    Gain_FiP32_Update(&M.smod.ba_half);
    Gain_FiP32_Update(&M.smod.bb_s3);
    Add_FiP32_Update(&M.smod.bvb);
    Sub_FiP32_Update(&M.smod.bvc);
}
#endif

#ifdef FOC_WIRED_INVPARK
static void wired_model_invpark(q31_t md, q31_t mq, q31_t sin, q31_t cos)
{
    M.svlim.bmd.Out = md;
    M.svlim.bmq.Out = mq;
    M.spark.bsin.Out = sin;
    M.spark.bcos.Out = cos;
    Mult_FiP32_Update(&M.smod.bd_c);
    Mult_FiP32_Update(&M.smod.bd_s);
    Mult_FiP32_Update(&M.smod.bq_c);
    Mult_FiP32_Update(&M.smod.bq_s);
    Sub_FiP32_Update(&M.smod.bm_alpha);
    Add_FiP32_Update(&M.smod.bm_beta);
}
#endif

#ifdef FOC_WIRED_INVCLARKE
static void wired_model_invclarke(q31_t alpha, q31_t beta)
{
    M.smod.bm_alpha.Out = alpha;
    M.smod.bm_beta.Out = beta;
    Gain_FiP32_Update(&M.smod.ba_half);
    Gain_FiP32_Update(&M.smod.bb_s3);
    Add_FiP32_Update(&M.smod.bvb);
    Sub_FiP32_Update(&M.smod.bvc);
}
#endif

#ifdef FOC_WIRED_MINMAX
static void wired_model_minmax(q31_t va, q31_t vb, q31_t vc)
{
    M.smod.bm_alpha.Out = va;
    M.smod.bvb.Out = vb;
    M.smod.bvc.Out = vc;
    Maximum_FiP32_Update(&M.smod.bmax_ab);
    Minimum_FiP32_Update(&M.smod.bmin_ab);
    Maximum_FiP32_Update(&M.smod.bvmax_ph);
    Minimum_FiP32_Update(&M.smod.bvmin_ph);
    Add_FiP32_Update(&M.smod.bmid);
    Gain_FiP32_Update(&M.smod.boffset);
    Add_FiP32_Update(&M.smod.bva_zs);
    Add_FiP32_Update(&M.smod.bvb_zs);
    Add_FiP32_Update(&M.smod.bvc_zs);
}
#endif

#ifdef FOC_WIRED_DUTY
static void wired_model_duty(q31_t za, q31_t zb, q31_t zc, bool fault)
{
    M.smod.bva_zs.Out = za;
    M.smod.bvb_zs.Out = zb;
    M.smod.bvc_zs.Out = zc;
    M.sprot.bfault.Out = fault;
    Not_Bool_Update(&M.sprot.bnfault);
    And_Bool_Update(&M.sprot.bactive);
    TypeConv_Bool_FiP32_Update(&M.sprot.bactive_q);
    Gain_FiP32_Update(&M.smod.bva_k);
    Gain_FiP32_Update(&M.smod.bvb_k);
    Gain_FiP32_Update(&M.smod.bvc_k);
    Add_FiP32_Update(&M.smod.bda_raw);
    Add_FiP32_Update(&M.smod.bdb_raw);
    Add_FiP32_Update(&M.smod.bdc_raw);
    Saturation_FiP32_Update(&M.smod.bda_sat);
    Saturation_FiP32_Update(&M.smod.bdb_sat);
    Saturation_FiP32_Update(&M.smod.bdc_sat);
    AutoSwitch_FiP32_Update(&M.smod.bda);
    AutoSwitch_FiP32_Update(&M.smod.bdb);
    AutoSwitch_FiP32_Update(&M.smod.bdc);
    Int2Real_FiP32_Float32_Update(&M.bduty_a_f);
    Int2Real_FiP32_Float32_Update(&M.bduty_b_f);
    Int2Real_FiP32_Float32_Update(&M.bduty_c_f);
}
#endif

void harness(void)
{
    const foc_ctrl_in_t in = nondet_foc_ctrl_in();
    mbd_foc_state_t post;

    mbd_foc_init();
    foc_ctrl_init();
    hand_foc_set_nondet_state();
    mbd_foc_set_coupled_state();
    wired_set_inports(&in);

#ifdef FOC_WIRED_STARTUP
    wired_model_startup();
    {
        /* the generator's speed_ref output is the rate limiter's Out (the cut of FOC_WIRED_SPEEDPI) */
        const q31_t w_est = hc_speed(&in);
        const foc_startup_out_t startup = hc_startup(&in, hc_speed_ref_in(in.w_ref), w_est);

        mbd_foc_get_state(&post);
        assert(foc_startup_coupled(&post));
        assert(M.sangle.bw_ref_rl.Out == startup.speed_ref);
    }
#endif

#ifdef FOC_WIRED_IDQ
    {
        static const q31_input_t CURRENT_INPUT = {FOC_CURRENT_TO_Q31, {-FOC_CURRENT_CLAMP, FOC_CURRENT_CLAMP}};
        const q31_t ia = q31_from_float(in.ia, &CURRENT_INPUT);
        const q31_t ib = q31_from_float(in.ib, &CURRENT_INPUT);
        const q31_t angle = wired_hand_startup(&in);
        const foc_sincos_t sc = foc_sincos(angle);
        const foc_dq_t i_dq = foc_park(foc_clarke(ia, ib), sc);
        const float hand_id = q31_to_float(i_dq.d, FOC_Q31_TO_CURRENT);
        const float hand_iq = q31_to_float(i_dq.q, FOC_Q31_TO_CURRENT);

        wired_model_startup();
        Real2Int_Float32_FiP32_Update(&M.sinp.bib_q);
        TypeConv_Bool_FiP32_Update(&M.sinp.bclosed_loop_q);
        Saturation_FiP32_Update(&M.sinp.bib_s);
        Gain_FiP32_Update(&M.sclarke.bib_k);
        Real2Int_Float32_FiP32_Update(&M.sinp.bia_q);
        Saturation_FiP32_Update(&M.sinp.bia_s);
        Gain_FiP32_Update(&M.sclarke.bia_k);
        Add_FiP32_Update(&M.sclarke.bi_beta);
        AutoSwitch_FiP32_Update(&M.sangle.btheta);
        Cos_FiP32_Update(&M.spark.bcos);
        Sin_FiP32_Update(&M.spark.bsin);
        Mult_FiP32_Update(&M.spark.ba_c);
        Mult_FiP32_Update(&M.spark.ba_s);
        Mult_FiP32_Update(&M.spark.bb_c);
        Mult_FiP32_Update(&M.spark.bb_s);
        Add_FiP32_Update(&M.spark.bid);
        Sub_FiP32_Update(&M.spark.biq);
        Int2Real_FiP32_Float32_Update(&M.bid_f);
        Int2Real_FiP32_Float32_Update(&M.biq_f);

        assert(M.spark.bid.Out == i_dq.d);
        assert(M.spark.biq.Out == i_dq.q);
        assert(foc_float_same(M.bid_f.Out, hand_id));
        assert(foc_float_same(M.biq_f.Out, hand_iq));
    }
#endif

#ifdef FOC_WIRED_CLARKE
    {
        const q31_t ia = hc_current_in(in.ia);
        const q31_t ib = hc_current_in(in.ib);
        const foc_ab_t ab = hc_clarke(ia, ib);

        Real2Int_Float32_FiP32_Update(&M.sinp.bib_q);
        Saturation_FiP32_Update(&M.sinp.bib_s);
        Gain_FiP32_Update(&M.sclarke.bib_k);
        Real2Int_Float32_FiP32_Update(&M.sinp.bia_q);
        Saturation_FiP32_Update(&M.sinp.bia_s);
        Gain_FiP32_Update(&M.sclarke.bia_k);
        Add_FiP32_Update(&M.sclarke.bi_beta);

        assert(M.sinp.bia_s.Out != INT32_MIN); /* no Mult rewrites it in place (bench/foc_wired_closure.py) */
        assert(M.sinp.bia_s.Out == ab.alpha); /* the model feeds alpha = ia straight into the Park products */
        assert(M.sclarke.bi_beta.Out == ab.beta);
    }
#endif

#ifdef FOC_WIRED_TRIG
    {
        const q31_t angle = wired_hand_startup(&in);
        const foc_sincos_t sc = foc_sincos(angle);

        wired_model_startup();
        TypeConv_Bool_FiP32_Update(&M.sinp.bclosed_loop_q);
        AutoSwitch_FiP32_Update(&M.sangle.btheta);
        Cos_FiP32_Update(&M.spark.bcos);
        Sin_FiP32_Update(&M.spark.bsin);

        assert(M.sangle.btheta.Out == angle);
        assert(M.spark.bsin.Out == sc.sin);
        assert(M.spark.bcos.Out == sc.cos);
    }
#endif

#ifdef FOC_WIRED_PARK
    {
        const q31_t alpha = nondet_int32();
        const q31_t beta = nondet_int32();
        const foc_sincos_t sc = {nondet_int32(), nondet_int32()};
        foc_ab_t ab;
        foc_dq_t i_dq;

        /* Any int32 values, INT32_MIN included. The generated Mult rewrites an INT32_MIN input in place (to -INT32_MAX);
         * the hand code fixes it up locally. Every later reader of these signals in the step is another Mult
         * (the inverse Park), which applies the same fix-up, so the two agree on every product either way. */
        ab.alpha = alpha;
        ab.beta = beta;
        i_dq = hc_park(ab, sc);

        M.sinp.bia_s.Out = alpha;
        M.sclarke.bi_beta.Out = beta;
        M.spark.bsin.Out = sc.sin;
        M.spark.bcos.Out = sc.cos;
        Mult_FiP32_Update(&M.spark.ba_c);
        Mult_FiP32_Update(&M.spark.ba_s);
        Mult_FiP32_Update(&M.spark.bb_c);
        Mult_FiP32_Update(&M.spark.bb_s);
        Add_FiP32_Update(&M.spark.bid);
        Sub_FiP32_Update(&M.spark.biq);
        Int2Real_FiP32_Float32_Update(&M.bid_f);
        Int2Real_FiP32_Float32_Update(&M.biq_f);

        assert(M.spark.bid.Out == i_dq.d);
        assert(M.spark.biq.Out == i_dq.q);
        assert(foc_float_same(M.bid_f.Out, q31_to_float(i_dq.d, FOC_Q31_TO_CURRENT)));
        assert(foc_float_same(M.biq_f.Out, q31_to_float(i_dq.q, FOC_Q31_TO_CURRENT)));
    }
#endif

#ifdef FOC_WIRED_FAULT
    {
        const q31_t id = nondet_int32();
        const q31_t iq = nondet_int32();
        bool fault;

        /* the one value the generated L2Norm cannot take (its int64 sum of squares overflows for both INT32_MIN): id
         * and iq are outputs of Add_FiP32 / Sub_FiP32 (spark.bid, spark.biq), which saturate to +-INT32_MAX
         * (foc_02i asserts q31_add, q31_sub and the model's Add / Sub never return INT32_MIN) */
        __CPROVER_assume((id != INT32_MIN) && (iq != INT32_MIN));
        fault = hc_fault(&in, id, iq);

        /* any (id, iq) the model's park outputs could carry: the inputs of i_mag */
        M.spark.bid.Out = id;
        M.spark.biq.Out = iq;
        LoopBreaker_Bool_Update(&M.sprot.bfault_prev);
        L2Norm_FiP32_Update(&M.sprot.bi_mag);
        AutoSwitch_FiP32_Update(&M.sprot.bover_q);
        TypeConv_FiP32_Bool_Update(&M.sprot.bover);
        Or_Bool_Update(&M.sprot.bover_or_latched);
        And_Bool_Update(&M.sprot.bfault);
        mbd_foc_get_state(&post);

        assert(M.sprot.bfault.Out == fault);
        assert(foc_protection_coupled(&post));
    }
#endif
#ifdef FOC_WIRED_SPEED
    {
        const q31_t w_est = hc_speed(&in);

        wired_model_speed();
        mbd_foc_get_state(&post);

        assert(M.sspeed.bw_est.Out == w_est);
        assert(M.sspeed.bw_est.Out != INT32_MIN); /* no Mult rewrites it in place (bench/foc_wired_closure.py) */
        assert(foc_float_same(M.bw_est_f.Out, q31_to_float(w_est, FOC_Q31_TO_SPEED)));
        assert(foc_speed_coupled(&post));
    }
#endif

#ifdef FOC_WIRED_RADIUS
    {
        const q31_t radius = hc_radius(hc_vdc_in(in.vdc));

        wired_model_radius();

        assert(M.scurr.bvmax.Out == radius);
        assert(M.scurr.bvmin.Out == q31_neg(radius));
    }
#endif

#ifdef FOC_WIRED_DLOOP
    {
        foc_dq_t i;
        const q31_t w_est = nondet_int32();
        const q31_t radius = nondet_int32();
        const bool fault = nondet_bool();
        q31_t vd;

        /* id, iq: outputs of the saturating Add / Sub (foc_02i); not needed here, kept equal to foc_wired FAULT */
        i.d = nondet_int32();
        i.q = nondet_int32();
        vd = hc_vd(i, w_est, radius, hc_active(&in, fault));
        wired_model_dloop(i.d, i.q, w_est, radius, fault);

        assert(M.scurr.bvd.Out == vd);
        assert(foc_pi_coupled(M.scurr.bpi_d.i_old, M.scurr.bpi_d.enable_old, s_ctrl.d_pi.integral));
    }
#endif

#ifdef FOC_WIRED_QLOOP
    {
        foc_dq_t i;
        const q31_t iq_ref = nondet_int32();
        const q31_t w_est = nondet_int32();
        const q31_t radius = nondet_int32();
        const bool fault = nondet_bool();
        q31_t vq;

        i.d = nondet_int32();
        i.q = nondet_int32();
        vq = hc_vq(i, iq_ref, w_est, radius, hc_active(&in, fault));
        wired_model_qloop(i.d, i.q, iq_ref, w_est, radius, fault);

        assert(M.scurr.bvq.Out == vq);
        assert(foc_pi_coupled(M.scurr.bpi_q.i_old, M.scurr.bpi_q.enable_old, s_ctrl.q_pi.integral));
    }
#endif

#ifdef FOC_WIRED_SPEEDPI
    {
        const q31_t ramp_out = nondet_int32();
        const q31_t w_est = nondet_int32();
        const bool fault = nondet_bool();
        q31_t iq_ref;

        /* the limits of the speed PI are the model's two constant blocks */
        assert(M.scurr.sw.bhi.Out == FOC_IQ_REF_LIMIT);
        assert(M.scurr.sw.blo.Out == -FOC_IQ_REF_LIMIT);
        iq_ref = hc_iq_ref(ramp_out, w_est, hc_active(&in, fault));
        wired_model_speedpi(ramp_out, w_est, fault);

        assert(M.scurr.sw.bpi.Out == iq_ref);
        assert(foc_pi_coupled(M.scurr.sw.bpi.i_old, M.scurr.sw.bpi.enable_old, s_ctrl.speed_pi.integral));
    }
#endif

#ifdef FOC_WIRED_VLIM
    {
        foc_dq_t v;
        foc_dq_t lim;
        const q31_t radius = nondet_int32();

        v.d = nondet_int32();
        v.q = nondet_int32();
        /* vd, vq are outputs of the saturating Add (foc_02i): never INT32_MIN, the one input pair L2Norm cannot take */
        __CPROVER_assume((v.d != INT32_MIN) && (v.q != INT32_MIN));
        lim = hc_limit(v, radius);
        wired_model_vlim(v.d, v.q, radius);

        assert(M.svlim.bvd_l.Out == lim.d);
        assert(M.svlim.bvq_l.Out == lim.q);
    }
#endif

#ifdef FOC_WIRED_BUS
    {
        foc_dq_t v;
        foc_dq_t comp;
        const q31_t radius = nondet_int32();

        v.d = nondet_int32();
        v.q = nondet_int32();
        comp = hc_bus(v, radius);
        wired_model_bus(v.d, v.q, radius);

        assert(M.svlim.bmd.Out == comp.d);
        assert(M.svlim.bmq.Out == comp.q);
    }
#endif

#ifdef FOC_WIRED_INVPC
    {
        foc_dq_t m;
        foc_sincos_t sc;
        foc_abc_t abc;

        m.d = nondet_int32();
        m.q = nondet_int32();
        sc.sin = nondet_int32();
        sc.cos = nondet_int32();
        abc = hc_inv_clarke(hc_inv_park(m, sc));
        wired_model_invpc(m.d, m.q, sc.sin, sc.cos);

        assert(M.smod.bm_alpha.Out == abc.a);
        assert(M.smod.bvb.Out == abc.b);
        assert(M.smod.bvc.Out == abc.c);
    }
#endif

#ifdef FOC_WIRED_INVPARK
    {
        foc_dq_t m;
        foc_sincos_t sc;
        foc_ab_t ab;

        m.d = nondet_int32();
        m.q = nondet_int32();
        sc.sin = nondet_int32();
        sc.cos = nondet_int32();
        ab = hc_inv_park(m, sc);
        wired_model_invpark(m.d, m.q, sc.sin, sc.cos);

        assert(M.smod.bm_alpha.Out == ab.alpha);
        assert(M.smod.bm_beta.Out == ab.beta);
    }
#endif

#ifdef FOC_WIRED_INVCLARKE
    {
        foc_ab_t ab;
        foc_abc_t abc;

        ab.alpha = nondet_int32();
        ab.beta = nondet_int32();
        abc = hc_inv_clarke(ab);
        wired_model_invclarke(ab.alpha, ab.beta);

        assert(M.smod.bm_alpha.Out == abc.a);
        assert(M.smod.bvb.Out == abc.b);
        assert(M.smod.bvc.Out == abc.c);
    }
#endif

#ifdef FOC_WIRED_MINMAX
    {
        foc_abc_t m;
        foc_abc_t z;

        m.a = nondet_int32();
        m.b = nondet_int32();
        m.c = nondet_int32();
        z = hc_inject(m);
        wired_model_minmax(m.a, m.b, m.c);

        assert(M.smod.bva_zs.Out == z.a);
        assert(M.smod.bvb_zs.Out == z.b);
        assert(M.smod.bvc_zs.Out == z.c);
    }
#endif

#ifdef FOC_WIRED_DUTY
    {
        foc_abc_t z;
        foc_abc_t duty;
        const bool fault = nondet_bool();

        z.a = nondet_int32();
        z.b = nondet_int32();
        z.c = nondet_int32();
        duty = hc_duties(z, hc_active(&in, fault));
        wired_model_duty(z.a, z.b, z.c, fault);

        assert(M.smod.bda.Out == duty.a);
        assert(M.smod.bdb.Out == duty.b);
        assert(M.smod.bdc.Out == duty.c);
        assert(foc_float_same(M.bduty_a_f.Out, q31_to_float(duty.a, FOC_Q31_TO_DUTY)));
        assert(foc_float_same(M.bduty_b_f.Out, q31_to_float(duty.b, FOC_Q31_TO_DUTY)));
        assert(foc_float_same(M.bduty_c_f.Out, q31_to_float(duty.c, FOC_Q31_TO_DUTY)));
    }
#endif
}

#endif /* FOC_WIRED_HARNESS_H */
