import 'package:flutter/material.dart';
import 'package:mobile_scanner/mobile_scanner.dart';
import 'package:provider/provider.dart';

import '../app_state.dart';
import '../util.dart';

/// Scan the meeting QR (or type the code) to mark attendance.
class ScanScreen extends StatefulWidget {
  const ScanScreen({super.key});

  @override
  State<ScanScreen> createState() => _ScanScreenState();
}

class _ScanScreenState extends State<ScanScreen> {
  final _controller = MobileScannerController(detectionSpeed: DetectionSpeed.noDuplicates);
  final _code = TextEditingController();
  bool _busy = false;

  @override
  void dispose() {
    _controller.dispose();
    _code.dispose();
    super.dispose();
  }

  Future<void> _checkIn(String code) async {
    if (_busy || code.trim().isEmpty) return;
    setState(() => _busy = true);
    final app = context.read<AppState>();
    final r = await guard(context, () => app.api.post('/api/meetings/checkin', {'code': code.trim().toUpperCase()}));
    if (!mounted) return;
    setState(() => _busy = false);
    if (r is Map) {
      final late = r['status'] == 'late';
      await showDialog<void>(
        context: context,
        builder: (_) => AlertDialog(
          icon: Icon(late ? Icons.schedule : Icons.check_circle, color: late ? Colors.orange : Colors.green, size: 48),
          title: Text(late ? 'Checked in (late)' : 'You are checked in'),
          content: const Text('Have a great meeting!'),
          actions: [TextButton(onPressed: () => Navigator.pop(context), child: const Text('OK'))],
        ),
      );
      if (mounted) Navigator.pop(context, true);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Meeting check-in')),
      body: Column(children: [
        Expanded(
          child: Stack(children: [
            MobileScanner(
              controller: _controller,
              onDetect: (capture) {
                final value = capture.barcodes.isEmpty ? null : capture.barcodes.first.rawValue;
                if (value != null) _checkIn(value);
              },
              errorBuilder: (context, error, child) => const Center(
                child: Padding(
                  padding: EdgeInsets.all(24),
                  child: Text('Camera not available. Type the code shown at the venue below.', textAlign: TextAlign.center),
                ),
              ),
            ),
            Center(
              child: Container(
                width: 240,
                height: 240,
                decoration: BoxDecoration(border: Border.all(color: Colors.white, width: 3), borderRadius: BorderRadius.circular(16)),
              ),
            ),
            if (_busy) const Center(child: CircularProgressIndicator()),
          ]),
        ),
        SafeArea(
          top: false,
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Row(children: [
              Expanded(
                child: TextField(
                  controller: _code,
                  textCapitalization: TextCapitalization.characters,
                  decoration: const InputDecoration(labelText: 'Or type the 6-character code'),
                  onSubmitted: _checkIn,
                ),
              ),
              const SizedBox(width: 10),
              FilledButton(onPressed: _busy ? null : () => _checkIn(_code.text), child: const Text('Check in')),
            ]),
          ),
        ),
      ]),
    );
  }
}
