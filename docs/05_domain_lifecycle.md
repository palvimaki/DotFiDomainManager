# Domain lifecycle (conceptual)

States (labels, not strict FSM):
- candidate: seen on droplist, evaluated
- queued: /catch queued for dropcatch provider
- acquired: success via catch or /register
- provisioned: Cloudflare zone exists + DNS template applied
- lander_ready: lander content generated and served
- core: in Core500 (keep-by-default)
- probation: owned but requires review; silence=renew; explicit prune needed
- prune: marked do-not-renew candidate (overrideable)
- sold: transferred out / no longer owned

Key: register/catch share the same "on_domain_acquired" pipeline.
