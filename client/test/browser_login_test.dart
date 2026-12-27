import 'dart:async';
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ideal_invention/features/accounts/browser_auth_api.dart';
import 'package:ideal_invention/main.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  const current = {
    'id': '12345678-1234-4123-9123-123456789abc',
    'created_at': '2026-12-24T21:05:00Z',
    'current': true,
  };
  const other = {
    'id': '22345678-1234-4123-a123-123456789abc',
    'created_at': '2026-12-24T21:12:00Z',
    'current': false,
  };
  final posted = <String>[];
  final phone = '07' + '0' * 8;
  final code = '1' * 6;
  bool signedIn = false,
      hasOther = true,
      lost = false,
      unavailable = false,
      denyLogout = false;
  Completer<void>? pending;
  bool denyRevoke = false;
  int reads = 0;
  setUp(() {
    posted.clear();
    denyRevoke = false;
    reads = 0;
    signedIn = lost = unavailable = denyLogout = false;
    hasOther = true;
    pending = null;
  });
  BrowserAuthApi create() => BrowserAuthApi(
    Uri.parse('https://shop.example.test'),
    MockClient((r) async {
      final path = r.url.path;
      if (path == '/auth/csrf') return http.Response('', 204);
      if (path == '/auth/devices') {
        reads++;
        await pending?.future;
        if (unavailable) return http.Response('untrusted', 503);
        if (!signedIn) return http.Response('', 401);
        return http.Response(
          jsonEncode({
            'devices': [current, if (hasOther) other],
          }),
          200,
          headers: {'content-type': 'application/json'},
        );
      }
      posted.add(path);
      if (path == '/auth/otp/request') return http.Response('', 202);
      if (path == '/auth/otp/verify') {
        if (jsonDecode(r.body)['code'] != code)
          return http.Response('untrusted', 401);
        signedIn = true;
        if (lost) throw http.ClientException('untrusted');
        return http.Response('', 204);
      }
      if (path == '/auth/devices/${other["id"]}/revoke') {
        if (denyRevoke) return http.Response('', 503);
        hasOther = false;
        return http.Response('', 204);
      }
      if (path == '/auth/logout') {
        if (denyLogout) return http.Response('untrusted', 503);
        signedIn = false;
        return http.Response('', 204);
      }
      fail('unexpected request');
    }),
    () => 'csrftoken=${"a" * 32}',
  );
  Future<void> start(WidgetTester t, [bool sw = false]) async {
    t.view.physicalSize = const Size(320, 568);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await t.pumpWidget(
      ShopApp(locale: Locale(sw ? 'sw' : 'en'), browserFactory: create),
    );
    await t.pumpAndSettle();
  }

  Future<void> tap(WidgetTester t, String title) async {
    final target = find.text(title);
    await t.ensureVisible(target);
    await t.tap(target);
    await t.pumpAndSettle();
  }

  Future<void> submit(WidgetTester t, String value) async {
    await t.enterText(find.byType(TextField), value);
    await t.pump();
    await t.tap(find.byType(FilledButton));
    await t.pumpAndSettle();
  }

  testWidgets('changing language keeps a pending code and sends nothing', (
    t,
  ) async {
    await start(t);
    await submit(t, phone);
    expect(find.text('Verify code'), findsOneWidget);
    await tap(t, 'Kiswahili');
    expect(find.text('Thibitisha msimbo'), findsOneWidget);
    await tap(t, 'English');
    expect(find.text('Verify code'), findsOneWidget);
    expect(reads, 1);
    expect(posted, ['/auth/otp/request']);
    await submit(t, code);
    await tap(t, 'Kiswahili');
    expect(find.text('Kivinjari hiki'), findsOneWidget);
    expect(reads, 2);
    expect(posted, ['/auth/otp/request', '/auth/otp/verify']);
  });

  for (final sw in [false, true]) {
    testWidgets('login, confirm other device removal and sign out, sw=$sw', (
      t,
    ) async {
      await start(t, sw);
      final send = sw ? 'Tuma msimbo' : 'Send code';
      expect(find.text(send), findsOneWidget);
      await submit(t, phone);
      await submit(t, '2' * 6);
      expect(find.textContaining('untrusted'), findsNothing);
      expect(
        find.text(sw ? 'Thibitisha msimbo' : 'Verify code'),
        findsOneWidget,
      );
      await submit(t, code);
      expect(find.text(sw ? 'Kivinjari hiki' : 'This browser'), findsOneWidget);
      expect(find.textContaining(current['id'] as String), findsNothing);
      expect(find.textContaining('00:05'), findsOneWidget);
      final revoke = sw ? 'Ondoa ufikiaji' : 'Revoke access';
      await tap(t, revoke);
      await tap(t, sw ? 'Ghairi' : 'Cancel');
      expect(hasOther, isTrue);
      await tap(t, revoke);
      await tap(t, sw ? 'Thibitisha' : 'Confirm');
      expect(hasOther, isFalse);
      expect(find.text(revoke), findsNothing);
      await tap(t, sw ? 'Toka' : 'Sign out');
      expect(signedIn, isFalse);
      expect(find.text(send), findsOneWidget);
      expect(t.takeException(), isNull);
    });
  }
  testWidgets(
    'a lost login response is recovered without sending another proof',
    (t) async {
      lost = true;
      await start(t);
      await submit(t, phone);
      await submit(t, code);
      expect(find.text('This browser'), findsOneWidget);
      expect(posted, ['/auth/otp/request', '/auth/otp/verify']);
    },
  );
  testWidgets(
    'startup failure keeps sign-in closed until retry confirms state',
    (t) async {
      unavailable = true;
      await start(t);
      expect(find.byType(TextField), findsNothing);
      expect(find.textContaining('untrusted'), findsNothing);
      signedIn = true;
      unavailable = false;
      await tap(t, 'Try again');
      expect(find.text('This browser'), findsOneWidget);
    },
  );
  testWidgets(
    'resume revalidates an existing session and clears revoked access',
    (t) async {
      signedIn = true;
      await start(t);
      expect(find.text('This browser'), findsOneWidget);
      t.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
      await t.pump();
      expect(find.text('This browser'), findsNothing);
      signedIn = false;
      pending = Completer<void>();
      t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await t.pump();
      expect(find.text('This browser'), findsNothing);
      pending!.complete();
      await t.pumpAndSettle();
      expect(find.text('Send code'), findsOneWidget);
      expect(reads, 2);
    },
  );
  testWidgets(
    'leaving to read an SMS preserves the challenge but clears digits',
    (t) async {
      await start(t);
      await submit(t, phone);
      await t.enterText(find.byType(TextField), code);
      t.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
      await t.pump();
      t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await t.pumpAndSettle();
      expect(find.text('Verify code'), findsOneWidget);
      expect(
        t.widget<TextField>(find.byType(TextField)).controller!.text,
        isEmpty,
      );
      await submit(t, code);
      expect(find.text('This browser'), findsOneWidget);
    },
  );
  testWidgets(
    'failed sign-out is visible and cannot pretend to clear the cookie',
    (t) async {
      signedIn = denyLogout = true;
      await start(t);
      await tap(t, 'Sign out');
      expect(find.text('Send code'), findsNothing);
      expect(find.text('Sign-out could not be confirmed.'), findsOneWidget);
      denyLogout = false;
      await tap(t, 'Sign out');
      expect(find.text('Send code'), findsOneWidget);
    },
  );

  testWidgets(
    'visible timestamps include seconds and failed removal never disappears',
    (t) async {
      signedIn = denyRevoke = true;
      await start(t);
      expect(find.textContaining('00:12:00'), findsOneWidget);
      await tap(t, 'Revoke access');
      await tap(t, 'Confirm');
      expect(
        find.text('Access removal could not be confirmed.'),
        findsOneWidget,
      );
      expect(find.text('Revoke access'), findsOneWidget);
      expect(posted.length, 1);
    },
  );
  testWidgets('refresh purges a session revoked elsewhere', (t) async {
    signedIn = true;
    await start(t);
    signedIn = false;
    await t.tap(find.byTooltip('Refresh devices'));
    await t.pumpAndSettle();
    expect(find.text('Send code'), findsOneWidget);
    expect(posted, isEmpty);
  });
}
