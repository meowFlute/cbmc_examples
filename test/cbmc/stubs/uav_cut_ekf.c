/*
 * Compositional cut for uav_14_step_gps: the attitude EKF's roll output is
 * replaced, on both sides, by a free value: the same bits, or a NaN on each side.
 *
 * Why: the GPS smoother consumes this step's roll estimate. Without the cut,
 * the GPS proof recomputes the whole EKF in both implementations and must
 * prove that equivalence again under the GPS miter, which no solver finishes.
 * A one-sided cut is not enough either: the model's EKF stays in the formula
 * and the refinement loop keeps refining its operations.
 *
 * How: the harness (UAV_CUT_EKF) picks a nondet mbd_uav_estimate_t and calls
 * mbd_uav_cut_ekf(), which rewires the model's GPS roll inputs (gps/Cos5,
 * gps/Sin5) to its phi. This uav_ekf_step hands the same phi (and theta), or
 * another NaN if it is a NaN, to the hand code's GPS smoother.
 *
 * Justification (assume-guarantee): uav_14 then proves the GPS outputs and
 * registers equal for EVERY pair of roll values that are the same bit for bit
 * or both NaN. uav_13_step_ekf proves that the two EKFs produce such a pair.
 *
 * Only uav_ekf_step is replaced (the rest of uav_attitude_ekf.c is compiled
 * unchanged); the EKF's own registers are not asserted by uav_14.
 */
#define uav_ekf_step uav_ekf_step_hand
#include "uav_attitude_ekf.c"
#undef uav_ekf_step

#include "x2c_uav_mbd_helper.h"

void uav_ekf_step(uav_attitude_ekf_t *ekf, const uav_ekf_input_t *in, bool first);

void uav_ekf_step(uav_attitude_ekf_t *ekf, const uav_ekf_input_t *in, bool first)
{
    mbd_uav_estimate_t e;

    (void)in;
    (void)first;
    mbd_uav_get_cut(&e);
    ekf->phi = e.phi;
    ekf->theta = e.theta;
}
