from antilogix.core.interfaces.auth import AuthProvider, Principal


class AllowAllAuth(AuthProvider):
    async def authenticate(self, request) -> Principal:
        return Principal(subject="custom-user", provider="custom")


def register(registry) -> None:
    registry.register_auth("custom", AllowAllAuth)
