# OPA sidecar for Azure Container Apps: only the platform authz policy is baked in.
# Test files (authz_test.rego) are deliberately excluded from the runtime image.
FROM openpolicyagent/opa:0.70.0-static
COPY policies/platform/authz.rego /policies/platform/authz.rego
USER 65532:65532
EXPOSE 8181
ENTRYPOINT ["/opa"]
CMD ["run", "--server", "--addr", "0.0.0.0:8181", "--log-level", "info", "/policies"]
