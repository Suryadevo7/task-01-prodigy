import React, { useEffect, useState } from 'react';
import { View, Text, Button, Alert, StyleSheet } from 'react-native';
import * as Location from 'expo-location';
import client from '../api/client';
import { useAuth } from '../state/auth';
import { useWS } from '../state/websocket';

export default function BabysitterDashboard() {
  const { user } = useAuth();
  const { addListener, send } = useWS();
  const [isOnline, setIsOnline] = useState(false);
  const [coords, setCoords] = useState<{ lat: number; lng: number } | null>(null);

  useEffect(() => {
    (async () => {
      const { status } = await Location.requestForegroundPermissionsAsync();
      if (status === 'granted') {
        const loc = await Location.getCurrentPositionAsync({});
        setCoords({ lat: loc.coords.latitude, lng: loc.coords.longitude });
      }
    })();
  }, []);

  useEffect(() => {
    return addListener((msg) => {
      if (msg?.type === 'booking_request') {
        const bookingId = msg.payload?.booking_id;
        const timeout = msg.payload?.timeout_seconds || 15;
        Alert.alert(
          'New Booking Request',
          `A parent requested a booking. Respond within ${timeout} seconds.`,
          [
            { text: 'Reject', style: 'destructive', onPress: () => send({ type: 'booking_response', payload: { booking_id: bookingId, decision: 'reject' } }) },
            { text: 'Accept', onPress: () => send({ type: 'booking_response', payload: { booking_id: bookingId, decision: 'accept' } }) },
          ],
          { cancelable: false }
        );
      }
    });
  }, [addListener, send]);

  const toggleOnline = async () => {
    try {
      const next = !isOnline;
      await client.post(`/bookings/babysitter/online/${next}`);
      setIsOnline(next);
    } catch (e: any) {
      Alert.alert('Error', e?.response?.data?.detail || 'Failed to update status');
    }
  };

  return (
    <View style={styles.container}>
      <Text style={styles.title}>Babysitter Dashboard</Text>
      <Button title={isOnline ? 'Go Offline' : 'Go Online'} onPress={toggleOnline} />
      <View style={{ height: 12 }} />
      <Text>Current Location: {coords ? `${coords.lat.toFixed(5)}, ${coords.lng.toFixed(5)}` : 'Unknown'}</Text>
      <Text>User: {user?.email}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: 16 },
  title: { fontSize: 24, fontWeight: 'bold', marginBottom: 16 },
});