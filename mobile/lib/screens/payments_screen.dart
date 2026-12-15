import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:razorpay_flutter/razorpay_flutter.dart';

import '../app_state.dart';
import '../util.dart';

/// Membership fee: pay online (Razorpay) when set up, otherwise pay by UPI and share the reference.
class PaymentsScreen extends StatefulWidget {
  const PaymentsScreen({super.key});

  @override
  State<PaymentsScreen> createState() => _PaymentsScreenState();
}

class _PaymentsScreenState extends State<PaymentsScreen> {
  Razorpay? _razorpay;
  String? _orderId;
  Key _key = UniqueKey();
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _razorpay = Razorpay()
      ..on(Razorpay.EVENT_PAYMENT_SUCCESS, _onSuccess)
      ..on(Razorpay.EVENT_PAYMENT_ERROR, _onError)
      ..on(Razorpay.EVENT_EXTERNAL_WALLET, _onWallet);
  }

  @override
  void dispose() {
    _razorpay?.clear();
    super.dispose();
  }

  void _refresh() => setState(() => _key = UniqueKey());

  Future<void> _payOnline() async {
    setState(() => _busy = true);
    final app = context.read<AppState>();
    final o = await guard(context, () => app.api.post('/api/payments/order', {'purpose': 'renewal'}));
    if (!mounted) return;
    setState(() => _busy = false);
    if (o is! Map) return;
    _orderId = o['order_id'].toString();
    _razorpay!.open({
      'key': o['key_id'],
      'amount': o['amount'],
      'currency': o['currency'],
      'name': o['name'],
      'description': o['description'],
      'order_id': o['order_id'],
      'prefill': o['prefill'],
      'theme': {'color': app.config['primary_color'] ?? '#1F3864'},
    });
  }

  Future<void> _onSuccess(PaymentSuccessResponse r) async {
    final app = context.read<AppState>();
    final ok = await guard(context, () => app.api.post('/api/payments/verify', {
          'order_id': r.orderId ?? _orderId,
          'payment_id': r.paymentId,
          'signature': r.signature,
        }));
    if (!mounted) return;
    if (ok != null) {
      showMsg(context, 'Payment received. Thank you!');
      await guard(context, app.refreshUser);
    }
    _refresh();
  }

  void _onError(PaymentFailureResponse r) {
    if (mounted) showMsg(context, r.message ?? 'Payment was not completed', error: true);
  }

  void _onWallet(ExternalWalletResponse r) {
    if (mounted) showMsg(context, 'Complete the payment in ${r.walletName ?? 'your wallet'}');
  }

  Future<void> _payByUpi() async {
    final app = context.read<AppState>();
    final upi = (app.config['upi_id'] ?? '').toString();
    final fee = app.user?['membership_fee'] ?? app.config['annual_fee'] ?? 0;
    final ref = TextEditingController();
    if (upi.isNotEmpty) {
      final uri = 'upi://pay?pa=${Uri.encodeComponent(upi)}&pn=${Uri.encodeComponent(app.brandName)}'
          '&am=$fee&cu=INR&tn=${Uri.encodeComponent('Membership fee')}';
      await openUrl(context, uri);
    }
    if (!mounted) return;
    final submitted = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Share your UPI reference'),
        content: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          if (upi.isNotEmpty) Text('Pay ${money(fee, app.currency)} to UPI ID:\n$upi\n'),
          const Text('After paying, enter the 12-digit UPI reference (UTR) so the team can confirm it.'),
          const SizedBox(height: 12),
          TextField(controller: ref, decoration: const InputDecoration(labelText: 'UPI reference / UTR')),
        ]),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Submit')),
        ],
      ),
    );
    if (submitted != true || ref.text.trim().isEmpty || !mounted) return;
    final r = await guard(context, () => app.api.post('/api/payments/upi', {'reference': ref.text.trim(), 'amount': fee}));
    if (r != null && mounted) showMsg(context, 'Thanks! We will confirm your payment shortly.');
    _refresh();
  }

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    final u = app.user ?? {};
    final online = (app.config['razorpay_key_id'] ?? '').toString().isNotEmpty;
    final fee = app.user?['membership_fee'] ?? app.config['annual_fee'] ?? 0;
    return Scaffold(
      appBar: AppBar(title: const Text('Membership & payments')),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(u['membership_expires'] == null ? 'Membership fee not received yet' : 'Membership valid until ${shortDate(u['membership_expires'])}',
                  style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
              const SizedBox(height: 6),
              Text('Annual fee: ${money(fee, app.currency)}. Paying early adds a full year to your current end date.'),
              const SizedBox(height: 14),
              if (online)
                FilledButton.icon(
                  onPressed: _busy ? null : _payOnline,
                  icon: const Icon(Icons.payment),
                  label: Text('Pay ${money(fee, app.currency)} online'),
                  style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(48)),
                ),
              const SizedBox(height: 8),
              OutlinedButton.icon(
                onPressed: _payByUpi,
                icon: const Icon(Icons.qr_code),
                label: const Text('Pay by UPI and share reference'),
                style: OutlinedButton.styleFrom(minimumSize: const Size.fromHeight(48)),
              ),
            ]),
          ),
        ),
        const SizedBox(height: 12),
        Text('Payment history', style: Theme.of(context).textTheme.titleMedium),
        SizedBox(
          height: 420,
          child: Loader<List>(
            key: _key,
            load: () async => (await app.api.get('/api/payments/mine')) as List,
            builder: (context, list, _) => list.isEmpty
                ? ListView(children: const [EmptyState('No payments yet', icon: Icons.receipt_long)])
                : ListView(
                    children: list.map((p) {
                      final m = Map<String, dynamic>.from(p as Map);
                      return ListTile(
                        leading: const Icon(Icons.receipt_long),
                        title: Text('${label(m['purpose'])} · ${money(m['amount'], app.currency)}'),
                        subtitle: Text('${shortDate(m['paid_at'] ?? m['created_at'])} · ${(m['mode'] ?? '').toString().toUpperCase()} ${m['reference'] ?? ''}'),
                        trailing: Pill(m['status'].toString()),
                      );
                    }).toList(),
                  ),
          ),
        ),
      ]),
    );
  }
}
