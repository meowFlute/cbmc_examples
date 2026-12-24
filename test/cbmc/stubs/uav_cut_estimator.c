/*
 * Compositional cut for uav_15_step_lateral and uav_16_step_longitudinal: the
 * estimator's outputs are replaced, on both sides, by free values: the same
 * bits, or a NaN on each side.
 *
 * Why: guidance and both autopilot loops consume this step's estimate.
 * Without the cut, those proofs recompute the filters, the EKF and the GPS
 * smoother in both implementations and must prove them equivalent again
 * under the autopilot miter, which no solver finishes.
 *
 * How: the harness (UAV_CUT_ESTIMATE) picks a nondet mbd_uav_estimate_t and
 * calls mbd_uav_cut_estimate(), which rewires the estimate inputs of the
 * model's 11 truth/estimate selectors sel/* to it (nothing else outside est/
 * reads an estimator signal). This uav_estimator_step returns the same values
 * (another NaN for a NaN) to the hand code.
 *
 * Justification (assume-guarantee): uav_15/16 then prove the autopilot
 * outputs and registers equal for EVERY pair of estimates that agree bit for
 * bit or are both NaN.
 * uav_11_step_filters (p, q, r, h, Va, Vg), uav_13_step_ekf (phi, theta) and
 * uav_14_step_gps (pn, pe, chi) prove that the two estimators produce such a
 * pair.
 *
 * Only uav_estimator_step is replaced (the rest of uav_estimator.c is
 * compiled unchanged); the estimator's own registers are not asserted by
 * uav_15/16.
 */
#define uav_estimator_step uav_estimator_step_hand
#include "uav_estimator.c"
#undef uav_estimator_step

#include "x2c_uav_mbd_helper.h"

void uav_estimator_step(uav_estimator_t *est, const uav_sensors_t *sensors, bool first, uav_nav_t *nav);

void uav_estimator_step(uav_estimator_t *est, const uav_sensors_t *sensors, bool first, uav_nav_t *nav)
{
    mbd_uav_estimate_t e;

    (void)est;
    (void)sensors;
    (void)first;
    mbd_uav_get_cut(&e);
    nav->pn = e.pn;
    nav->pe = e.pe;
    nav->h = e.h;
    nav->va = e.va;
    nav->phi = e.phi;
    nav->theta = e.theta;
    nav->chi = e.chi;
    nav->p = e.p;
    nav->q = e.q;
    nav->r = e.r;
    nav->vg = e.vg;
}
