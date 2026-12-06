/// Authenticated user profile returned by `/api/v1/auth/login` and `/me`.
class UserProfile {
  const UserProfile({
    required this.id,
    required this.email,
    required this.fullName,
    required this.isActive,
    required this.isSuperuser,
    required this.roles,
    required this.permissions,
    this.badgeNumber,
    this.phone,
    this.designation,
    this.departmentUnit,
  });

  final String id;
  final String email;
  final String fullName;
  final bool isActive;
  final bool isSuperuser;
  final List<String> roles;
  final List<String> permissions;
  final String? badgeNumber;
  final String? phone;
  final String? designation;
  final String? departmentUnit;

  bool hasPermission(String code) =>
      isSuperuser || permissions.contains(code);

  factory UserProfile.fromJson(Map<String, dynamic> json) {
    return UserProfile(
      id: json['id'] as String,
      email: json['email'] as String,
      fullName: json['full_name'] as String,
      isActive: json['is_active'] as bool? ?? true,
      isSuperuser: json['is_superuser'] as bool? ?? false,
      roles: (json['roles'] as List<dynamic>? ?? [])
          .map((e) => e.toString())
          .toList(),
      permissions: (json['permissions'] as List<dynamic>? ?? [])
          .map((e) => e.toString())
          .toList(),
      badgeNumber: json['badge_number'] as String?,
      phone: json['phone'] as String?,
      designation: json['designation'] as String?,
      departmentUnit: json['department_unit'] as String?,
    );
  }
}

/// JWT access/refresh token pair payload.
class TokenPair {
  const TokenPair({
    required this.accessToken,
    required this.refreshToken,
    required this.tokenType,
    required this.expiresInSeconds,
    required this.user,
  });

  final String accessToken;
  final String refreshToken;
  final String tokenType;
  final int expiresInSeconds;
  final UserProfile user;

  factory TokenPair.fromJson(Map<String, dynamic> json) {
    return TokenPair(
      accessToken: json['access_token'] as String,
      refreshToken: json['refresh_token'] as String,
      tokenType: json['token_type'] as String? ?? 'bearer',
      expiresInSeconds: json['expires_in_seconds'] as int? ?? 1800,
      user: UserProfile.fromJson(json['user'] as Map<String, dynamic>),
    );
  }
}
