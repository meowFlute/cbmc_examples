#ifndef UAV_STEP_HARNESS_H
#define UAV_STEP_HARNESS_H

/*
 * Shared body of the uav_1x_step_* and uav_20_master_inductive proofs: the
 * induction step of the hand-code / X2C bisimulation.
 *
 * Starting from ANY hand-code state and ANY model state coupled to it
 * (uav_state_map.h), with ANY input sample, one uav_ctrl_step() and one
 * X2C_Update() produce outputs that agree (bit-identical, or both NaN) and
 * post-states that are coupled again. Together with uav_01_init (the
 * power-on states are coupled), this proves by induction that the two
 * controllers agree on every output at every step, for every input sequence.
 *
 * The step proofs split the conclusion by subsystem: each one asserts only the
 * outputs and registers selected by the UAV_CHECK_* switches below (the
 * assumptions are always the full invariant), so CBMC slices away the rest.
 * The conjunction of the seven step proofs is the master proof.
 *
 * A proof harness defines the UAV_CHECK_* it needs, then includes this file.
 */

#include <assert.h>

#include "uav_ctrl.c"

#include "uav_state_map.h"

#ifndef UAV_CHECK_MODES
#define UAV_CHECK_MODES 0
#endif
#ifndef UAV_CHECK_FILTERS
#define UAV_CHECK_FILTERS 0
#endif
#ifndef UAV_CHECK_RUDDER
#define UAV_CHECK_RUDDER 0
#endif
#ifndef UAV_CHECK_EKF
#define UAV_CHECK_EKF 0
#endif
#ifndef UAV_CHECK_GPS
#define UAV_CHECK_GPS 0
#endif
#ifndef UAV_CHECK_LATERAL
#define UAV_CHECK_LATERAL 0
#endif
#ifndef UAV_CHECK_LONGITUDINAL
#define UAV_CHECK_LONGITUDINAL 0
#endif

/* Compositional cuts (see test/cbmc/stubs/uav_cut_*.c; the proof Makefile
 * links the matching stub): the subsystem's outputs become free values
 * that are the same on both sides, or NaN on both sides. */
#ifndef UAV_CUT_EKF
#define UAV_CUT_EKF 0
#endif
#ifndef UAV_CUT_ESTIMATE
#define UAV_CUT_ESTIMATE 0
#endif

uav_ctrl_in_t nondet_uav_ctrl_in(void);
mbd_uav_estimate_t nondet_mbd_uav_estimate(void);

void harness(void)
{
    const uav_ctrl_in_t in = nondet_uav_ctrl_in();
    uav_ctrl_out_t mbd;
    uav_ctrl_out_t hand;
    mbd_uav_state_t mbd_post;
    mbd_uav_state_t hand_post;

    /* any coupled pre-state */
    mbd_uav_init();
    uav_ctrl_init();
#if UAV_CUT_EKF || UAV_CUT_ESTIMATE
    /* before the pre-state: the AutoSwitch Status pointers must see the
     * rewired In3 */
    const mbd_uav_estimate_t cut = nondet_mbd_uav_estimate();
#endif
#if UAV_CUT_EKF
    mbd_uav_cut_ekf(&cut);
#endif
#if UAV_CUT_ESTIMATE
    mbd_uav_cut_estimate(&cut);
#endif
    hand_uav_set_nondet_state();
    mbd_uav_set_coupled_state();

    /* one step of each */
    mbd_uav_step(&in, &mbd);
    uav_ctrl_step(&in, &hand);

    mbd_uav_get_state(&mbd_post);
    hand_uav_get_state(&hand_post);

#if UAV_CHECK_MODES
    assert(uav_modes_coupled(&mbd_post, &hand_post));
#endif

#if UAV_CHECK_FILTERS
    assert(uav_fp_same(mbd.est_p, hand.est_p));
    assert(uav_fp_same(mbd.est_q, hand.est_q));
    assert(uav_fp_same(mbd.est_r, hand.est_r));
    assert(uav_fp_same(mbd.est_h, hand.est_h));
    assert(uav_fp_same(mbd.est_Va, hand.est_Va));
    assert(uav_fp_same(mbd.est_Vg, hand.est_Vg));
    assert(uav_filters_coupled(&mbd_post, &hand_post));
#endif

#if UAV_CHECK_RUDDER
    assert(uav_fp_same(mbd.delta_r, hand.delta_r));
    assert(uav_rudder_coupled(&mbd_post, &hand_post));
#endif

#if UAV_CHECK_EKF
    assert(uav_fp_same(mbd.est_phi, hand.est_phi));
    assert(uav_fp_same(mbd.est_theta, hand.est_theta));
    assert(uav_ekf_coupled(&mbd_post, &hand_post));
#endif

#if UAV_CHECK_GPS
    assert(uav_fp_same(mbd.est_pn, hand.est_pn));
    assert(uav_fp_same(mbd.est_pe, hand.est_pe));
    assert(uav_fp_same(mbd.est_chi, hand.est_chi));
    assert(uav_gps_coupled(&mbd_post, &hand_post));
#endif

#if UAV_CHECK_LATERAL
    assert(uav_fp_same(mbd.delta_a, hand.delta_a));
    assert(uav_fp_same(mbd.ref_phi, hand.ref_phi));
    assert(uav_fp_same(mbd.ref_chi, hand.ref_chi));
    assert(uav_lateral_coupled(&mbd_post, &hand_post));
#endif

#if UAV_CHECK_LONGITUDINAL
    assert(uav_fp_same(mbd.delta_e, hand.delta_e));
    assert(uav_fp_same(mbd.delta_t, hand.delta_t));
    assert(uav_fp_same(mbd.ref_h, hand.ref_h));
    assert(uav_fp_same(mbd.ref_theta, hand.ref_theta));
    assert(uav_longitudinal_coupled(&mbd_post, &hand_post));
#endif
}

#endif /* UAV_STEP_HARNESS_H */
